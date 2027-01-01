
"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import PersianDateTimeField from "@/components/task-creation/steps/PersianDateTimeField";
import { isValidDateTime } from "@/lib/task-payload";
import DashboardLayout from "@/components/layout/dashboard/DashboardLayout";
import { ApiRequestError } from "@/lib/task-api";
import {
  getMyBids,
  getMyBid,
  getDiscoverableTask,
  updateMyBid,
  deleteMyBid,
  type WorkerBidApi,
  type WorkerBidUpdate,
  type DiscoverableTaskApi,
} from "@/lib/worker-api";
import styles from "./MyBids.module.css";

type BidStatus = "pending" | "accepted" | "rejected";
type FilterStatus = "all" | BidStatus;
type SortOrder = "newest" | "oldest";

const statusLabels: Record<WorkerBidApi["status"], string> = {
  ACTIVE: "در انتظار بررسی",
  ACCEPTED: "پذیرفته‌شده",
  REJECTED: "ردشده",
  WITHDRAWN: "پس‌گرفته‌شده",
  EXPIRED: "منقضی‌شده",
};

function getFilterStatus(status: WorkerBidApi["status"]): BidStatus {
  if (status === "ACTIVE") return "pending";
  if (status === "ACCEPTED") return "accepted";
  return "rejected";
}

function formatNumber(value: number) {
  return new Intl.NumberFormat("fa-IR").format(value);
}

function formatDate(value: string) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "—";

  return new Intl.DateTimeFormat("fa-IR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatDuration(minutes: number) {
  if (!Number.isFinite(minutes) || minutes <= 0) return "—";

  const days = Math.ceil(minutes / 1440);

  if (days >= 1) return `${formatNumber(days)} روز`;

  return `${formatNumber(minutes)} دقیقه`;
}

function formatEmployerWage(bid: WorkerBidApi, task: DiscoverableTaskApi | undefined) {
  // The bid API retains the task budget even after discovery stops exposing the task.
  const amount = bid.task_wage_budget_amount ?? task?.wage_budget_amount;
  if (typeof amount !== "number" || !Number.isFinite(amount)) return null;

  const currencyLabels: Record<string, string> = {
    IRR: "ریال",
    IRT: "تومان",
    TOMAN: "تومان",
  };
  const code = bid.task_currency_code || task?.currency_code || "";
  const currency = currencyLabels[code.toUpperCase()] ?? code;

  return `${formatNumber(amount)} ${currency}`.trim();
}

function canManageBid(bid: WorkerBidApi, task: DiscoverableTaskApi | undefined, now: number) {
  return now > 0 && bid.status === "ACTIVE" && task?.status === "OPEN" &&
    new Date(task.proposal_deadline_at).getTime() > now &&
    (!bid.expires_at || new Date(bid.expires_at).getTime() > now);
}

function toLocalDateTime(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "";
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
    .toISOString().slice(0, 16);
}

function normalizeDigits(value: string) {
  return value.replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)))
    .trim();
}

type BidEditFields = { wage: string; duration: string; message: string; expiresAt: string };
type BidAction = { bidId: string; kind: "edit" | "delete" };

function bidActionError(error: unknown) {
  if (error instanceof ApiRequestError) {
    if (error.status === 401) return "نشست شما منقضی شده است. دوباره وارد شوید.";
    if (error.status === 403) return "اجازه تغییر این پیشنهاد را ندارید.";
    if (error.status === 404) return "پیشنهاد موردنظر پیدا نشد.";
    if (error.status === 400 || error.status === 409) {
      return "امکان انجام این عملیات وجود ندارد. اطلاعات پیشنهاد یا وضعیت و مهلت کار را بررسی کنید.";
    }
  }
  return "انجام عملیات ناموفق بود. دوباره تلاش کنید.";
}

export default function MyBidsPage() {
  const [bids, setBids] = useState<WorkerBidApi[]>([]);
  const [taskDetails, setTaskDetails] = useState<
    Record<string, DiscoverableTaskApi>
  >({});
  const [activeTab, setActiveTab] = useState<FilterStatus>("all");
  const [search, setSearch] = useState("");
  const [sortOrder, setSortOrder] = useState<SortOrder>("newest");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionNotices, setActionNotices] = useState<
    Record<string, string>
  >({});
  const [bidAction, setBidAction] = useState<BidAction | null>(null);
  const [editFields, setEditFields] = useState<BidEditFields>({ wage: "", duration: "", message: "", expiresAt: "" });
  const [actionError, setActionError] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const actionLock = useRef(false);
  const [clock, setClock] = useState(0);

  useEffect(() => {
    const initial = window.setTimeout(() => setClock(Date.now()), 0);
    const timer = window.setInterval(() => setClock(Date.now()), 1000);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadBids() {
      try {
        setLoading(true);
        setError(null);

        const result = await getMyBids();

        if (cancelled) return;

        setBids(result);

        const uniqueTaskIds = [...new Set(result.map((bid) => bid.task_id))];

        const taskResults = await Promise.allSettled(
          uniqueTaskIds.map(async (taskId) => {
            const task = await getDiscoverableTask(taskId);
            return { taskId, task };
          })
        );

        if (cancelled) return;

        const details: Record<string, DiscoverableTaskApi> = {};

        taskResults.forEach((result) => {
          if (result.status === "fulfilled") {
            details[result.value.taskId] = result.value.task;
          }
        });

        setTaskDetails(details);
      } catch (err) {
        if (cancelled) return;

        setError(
          err instanceof Error
            ? err.message
            : "دریافت پیشنهادهای شما با خطا مواجه شد."
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadBids();

    return () => {
      cancelled = true;
    };
  }, []);

  const bidStatistics = useMemo(() => {
    const pending = bids.filter((bid) => bid.status === "ACTIVE").length;
    const accepted = bids.filter((bid) => bid.status === "ACCEPTED").length;
    const rejected = bids.length - pending - accepted;

    return {
      total: bids.length,
      pending,
      accepted,
      rejected,
    };
  }, [bids]);

  const visibleBids = useMemo(() => {
    let result = [...bids];

    if (activeTab !== "all") {
      result = result.filter(
        (bid) => getFilterStatus(bid.status) === activeTab
      );
    }

    if (search.trim()) {
      const query = search.trim().toLowerCase();

      result = result.filter((bid) => {
        const task = taskDetails[bid.task_id];

        return (
          bid.task_id.toLowerCase().includes(query) ||
          bid.message.toLowerCase().includes(query) ||
          (bid.task_title || task?.title || "").toLowerCase().includes(query)
        );
      });
    }

    result.sort((a, b) => {
      const difference =
        new Date(b.created_at).getTime() -
        new Date(a.created_at).getTime();

      return sortOrder === "newest" ? difference : -difference;
    });

    return result;
  }, [bids, activeTab, search, sortOrder, taskDetails]);

  const tabs: { label: string; value: FilterStatus }[] = [
    { label: "همه پیشنهادها", value: "all" },
    { label: "در انتظار بررسی", value: "pending" },
    { label: "پذیرفته‌شده", value: "accepted" },
    { label: "ردشده و سایر", value: "rejected" },
  ];

  function openBidAction(bid: WorkerBidApi, kind: BidAction["kind"]) {
    if (actionLock.current || !canManageBid(bid, taskDetails[bid.task_id], clock)) return;
    setActionError("");
    setEditFields({
      wage: String(bid.proposed_wage_amount),
      duration: String(bid.proposed_duration_minutes),
      message: bid.message,
      expiresAt: toLocalDateTime(bid.expires_at),
    });
    setBidAction({ bidId: bid.bid_id, kind });
  }

  function closeBidAction() {
    if (actionLock.current) return;
    setBidAction(null);
    setActionError("");
  }

  function updateEditField(field: keyof BidEditFields, value: string) {
    setEditFields((previous) => ({ ...previous, [field]: value }));
    setActionError("");
  }

  const actionBid = bids.find((bid) => bid.bid_id === bidAction?.bidId);
  const actionTask = actionBid ? taskDetails[actionBid.task_id] : undefined;

  async function confirmBidAction() {
    if (!bidAction || !actionBid || actionLock.current) return;
    if (!canManageBid(actionBid, actionTask, clock)) {
      setActionError("مهلت یا وضعیت پیشنهاد تغییر کرده است و امکان تغییر آن وجود ندارد.");
      return;
    }

    const payload: WorkerBidUpdate = {};
    if (bidAction.kind === "edit") {
      const wageText = normalizeDigits(editFields.wage);
      const durationText = normalizeDigits(editFields.duration);
      const wage = Number(wageText);
      const duration = Number(durationText);
      const message = editFields.message.trim();
      if (!/^\d+$/.test(wageText) || !Number.isSafeInteger(wage) || wage < 0) {
        setActionError("مبلغ پیشنهادی باید یک عدد صحیح و نامنفی باشد.");
        return;
      }
      if (!/^\d+$/.test(durationText) || !Number.isInteger(duration) || duration < 1 || duration > 300) {
        setActionError("مدت انجام کار باید بین ۱ تا ۳۰۰ دقیقه باشد.");
        return;
      }
      if (!message) {
        setActionError("متن پیشنهاد را وارد کنید.");
        return;
      }
      if (wage !== actionBid.proposed_wage_amount) payload.proposed_wage_amount = wage;
      if (duration !== actionBid.proposed_duration_minutes) payload.proposed_duration_minutes = duration;
      if (message !== actionBid.message) payload.message = message;
      if (editFields.expiresAt !== toLocalDateTime(actionBid.expires_at)) {
        if (!editFields.expiresAt) {
          payload.expires_at = null;
        } else {
          const expires = new Date(editFields.expiresAt);
          if (!isValidDateTime(editFields.expiresAt) || expires.getTime() <= clock ||
              !actionTask || expires.getTime() > new Date(actionTask.proposal_deadline_at).getTime()) {
            setActionError("مهلت اعتبار باید در آینده و حداکثر تا مهلت دریافت پیشنهادهای کار باشد.");
            return;
          }
          payload.expires_at = expires.toISOString();
        }
      }
      if (!Object.keys(payload).length) {
        setActionError("برای ذخیره، حداقل یک مورد را تغییر دهید.");
        return;
      }
    }

    actionLock.current = true;
    setActionBusy(true);
    setActionError("");
    try {
      const updated = bidAction.kind === "edit"
        ? await updateMyBid(actionBid.bid_id, payload)
        : await deleteMyBid(actionBid.bid_id);
      setBids((previous) => previous.map((bid) => bid.bid_id === updated.bid_id ? updated : bid));
      setActionNotices((previous) => ({
        ...previous,
        [updated.bid_id]: bidAction.kind === "edit"
          ? "تغییرات پیشنهاد ذخیره شد."
          : "پیشنهاد با موفقیت پس گرفته شد.",
      }));
      setBidAction(null);
    } catch (error) {
      setActionError(bidActionError(error));
      // The bid may have been accepted or expired in the meantime.
      const refreshed = await Promise.allSettled([
        getMyBid(actionBid.bid_id),
        getDiscoverableTask(actionBid.task_id),
      ]);
      const freshBid = refreshed[0];
      const freshTask = refreshed[1];
      if (freshBid.status === "fulfilled") {
        setBids((previous) => previous.map((bid) => bid.bid_id === freshBid.value.bid_id ? freshBid.value : bid));
      }
      if (freshTask.status === "fulfilled") {
        setTaskDetails((previous) => ({ ...previous, [actionBid.task_id]: freshTask.value }));
      } else if (freshTask.reason instanceof ApiRequestError && freshTask.reason.status === 404) {
        setTaskDetails((previous) => {
          const next = { ...previous };
          delete next[actionBid.task_id];
          return next;
        });
      }
    } finally {
      actionLock.current = false;
      setActionBusy(false);
    }
  }

  return (
    <DashboardLayout
      title="پیشنهادهای ارسالی من"
      description="پیشنهادهایی که برای کارهای مختلف ارسال کرده‌اید را مشاهده کنید."
    >
      <section className={styles.bidPage}>
        <div className={styles.statistics}>
          <div className={styles.statCard}>
            <div>
              <strong>{formatNumber(bidStatistics.total)}</strong>
              <span>همه پیشنهادها</span>
            </div>
            <span className={`${styles.statIcon} ${styles.totalIcon}`}>
              ▤
            </span>
          </div>

          <div className={styles.statCard}>
            <div>
              <strong>{formatNumber(bidStatistics.pending)}</strong>
              <span>در انتظار بررسی</span>
            </div>
            <span className={`${styles.statIcon} ${styles.pendingIcon}`}>
              ◷
            </span>
          </div>

          <div className={styles.statCard}>
            <div>
              <strong>{formatNumber(bidStatistics.accepted)}</strong>
              <span>پذیرفته‌شده</span>
            </div>
            <span className={`${styles.statIcon} ${styles.acceptedIcon}`}>
              ✓
            </span>
          </div>

          <div className={styles.statCard}>
            <div>
              <strong>{formatNumber(bidStatistics.rejected)}</strong>
              <span>ردشده و سایر</span>
            </div>
            <span className={`${styles.statIcon} ${styles.rejectedIcon}`}>
              ×
            </span>
          </div>
        </div>

        <section className={styles.bidPanel}>
          <nav className={styles.tabs} aria-label="فیلتر وضعیت پیشنهادها">
            {tabs.map((tab) => (
              <button
                key={tab.value}
                type="button"
                className={`${styles.tab} ${
                  activeTab === tab.value ? styles.activeTab : ""
                }`}
                onClick={() => setActiveTab(tab.value)}
              >
                {tab.label}
              </button>
            ))}
          </nav>

          <div className={styles.toolbar}>
            <label className={styles.searchBox}>
              <input
                type="search"
                placeholder="جست‌وجو بر اساس عنوان کار یا متن پیشنهاد..."
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
              <span aria-hidden="true">⌕</span>
            </label>
          </div>

          <div className={styles.bidList}>
            {loading ? (
              <div className={styles.emptyState}>
                <strong>در حال دریافت پیشنهادها...</strong>
              </div>
            ) : error ? (
              <div className={styles.emptyState}>
                <strong>دریافت پیشنهادها ناموفق بود</strong>
                <p>{error}</p>
                <button
                  type="button"
                  onClick={() => window.location.reload()}
                >
                  تلاش مجدد
                </button>
              </div>
            ) : visibleBids.length > 0 ? (
              visibleBids.map((bid) => {
                const filterStatus = getFilterStatus(bid.status);
                const task = taskDetails[bid.task_id];
                const employerWage = formatEmployerWage(bid, task);

                return (
                  <article className={styles.bidCard} key={bid.bid_id}>
                    <div className={styles.bidHeader}>
                      <div className={styles.bidTitleGroup}>
                        <h2>
                          پیشنهاد برای کار:{" "}
                          {bid.task_title || task?.title || "عنوان کار در دسترس نیست"}
                        </h2>
                      </div>

                      <span
                        className={`${styles.statusBadge} ${
                          styles[`status_${filterStatus}`]
                        }`}
                      >
                        {statusLabels[bid.status]}
                      </span>
                    </div>

                    {bid.message && (
                      <p className={styles.bidDescription}>
                        {bid.message}
                      </p>
                    )}

                    <div className={styles.bidMeta}>
                      {employerWage !== null && (
                        <div>
                          <span>مبلغ اعلامی کارفرما:</span>
                          <strong>{employerWage}</strong>
                        </div>
                      )}

                      <div>
                        <span>مبلغ پیشنهاد شما:</span>
                        <strong>{formatNumber(bid.proposed_wage_amount)} ریال</strong>
                      </div>

                      <div>
                        <span>مدت زمان انجام:</span>
                        <strong>
                          {formatDuration(bid.proposed_duration_minutes)}
                        </strong>
                      </div>

                      <div>
                        <span>تاریخ ارسال:</span>
                        <strong>{formatDate(bid.created_at)}</strong>
                      </div>
                    </div>

                    {(bid.status === "ACCEPTED" || canManageBid(bid, task, clock)) && (
                      <div className={styles.bidActions}>
                        {bid.status === "ACCEPTED" && (
                          <Link
                            className="vaka-secondary-button"
                            href={`/user/tasks/${encodeURIComponent(bid.task_id)}`}
                          >
                            پیگیری مأموریت
                          </Link>
                        )}
                        {canManageBid(bid, task, clock) && (
                          <>
                            <button
                              type="button"
                              className={styles.editBidButton}
                              onClick={() => openBidAction(bid, "edit")}
                            >
                              ویرایش پیشنهاد
                            </button>
                            <button
                              type="button"
                              className={styles.withdrawButton}
                              onClick={() => openBidAction(bid, "delete")}
                            >
                              حذف پیشنهاد
                            </button>
                          </>
                        )}
                      </div>
                    )}

                    {actionNotices[bid.bid_id] && (
                      <p className={styles.actionNotice} role="status">
                        {actionNotices[bid.bid_id]}
                      </p>
                    )}
                  </article>
                );
              })
            ) : (
              <div className={styles.emptyState}>
                <span aria-hidden="true">⌕</span>
                <strong>
                  {bids.length === 0
                    ? "هنوز پیشنهادی ارسال نکرده‌اید."
                    : "پیشنهادی پیدا نشد"}
                </strong>
                <p>
                  {bids.length === 0
                    ? "پس از ارسال پیشنهاد برای یک کار، اطلاعات آن در این قسمت نمایش داده می‌شود."
                    : "عبارت جست‌وجو یا فیلتر انتخاب‌شده را تغییر دهید."}
                </p>

                {bids.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      setSearch("");
                      setActiveTab("all");
                    }}
                  >
                    پاک کردن فیلترها
                  </button>
                )}
              </div>
            )}
          </div>

          <div className={styles.panelFooter}>
            <span>
              نمایش {formatNumber(visibleBids.length)} پیشنهاد
            </span>

            <label>
              مرتب‌سازی:
              <select
                value={sortOrder}
                onChange={(event) =>
                  setSortOrder(event.target.value as SortOrder)
                }
              >
                <option value="newest">جدیدترین</option>
                <option value="oldest">قدیمی‌ترین</option>
              </select>
            </label>
          </div>
        </section>
      </section>

      {bidAction && actionBid && (
        <dialog className={styles.bidDialog}
          ref={dialog => { if (dialog && !dialog.open) dialog.showModal(); }}
          onCancel={event => { event.preventDefault(); closeBidAction(); }}
          aria-labelledby="bid-action-title" dir="rtl">
          <form onSubmit={event => { event.preventDefault(); void confirmBidAction(); }} noValidate>
            <div className={styles.modalHeader}>
              <h2 id="bid-action-title">{bidAction.kind === "edit" ? "ویرایش پیشنهاد" : "حذف پیشنهاد"}</h2>
              <button type="button" onClick={closeBidAction} disabled={actionBusy} aria-label="بستن">×</button>
            </div>
            {bidAction.kind === "edit" ? (
              <>
                <div className={styles.editContext}>
                  <span>پیشنهاد برای</span>
                  <strong>{actionBid.task_title}</strong>
                  {actionTask && <span>مهلت دریافت پیشنهادها <b>{formatDate(actionTask.proposal_deadline_at)}</b></span>}
                </div>
                <fieldset className={styles.bidEditFields} disabled={actionBusy}>
                  <div className={styles.editTerms}>
                    <label>مبلغ پیشنهادی (ریال)
                      <input inputMode="numeric" dir="ltr" value={editFields.wage}
                        onChange={event => updateEditField("wage", event.target.value)} />
                    </label>
                    <label>مدت انجام کار (دقیقه)
                      <input inputMode="numeric" dir="ltr" value={editFields.duration}
                        onChange={event => updateEditField("duration", event.target.value)} />
                    </label>
                  </div>
                  <label>متن پیشنهاد
                    <textarea rows={4} value={editFields.message}
                      onChange={event => updateEditField("message", event.target.value)} />
                  </label>
                  <PersianDateTimeField id="bid-expires" label="مهلت اعتبار پیشنهاد" optional
                    value={editFields.expiresAt} onChange={value => updateEditField("expiresAt", value)} />
                </fieldset>
              </>
            ) : (
              <p className={styles.modalDescription}>
                آیا از حذف این پیشنهاد مطمئن هستید؟ پیشنهاد پس گرفته می‌شود و امکان ارسال مجدد پیشنهاد برای همین کار وجود ندارد.
              </p>
            )}
            {actionError && <p className={styles.bidActionError} role="alert">{actionError}</p>}
            <div className={styles.bidActions}>
              <button type="button" className={styles.modalCloseButton} onClick={closeBidAction} disabled={actionBusy}>انصراف</button>
              <button type="submit" className={bidAction.kind === "delete" ? styles.withdrawButton : "vaka-primary-button"}
                disabled={actionBusy || !canManageBid(actionBid, actionTask, clock)}>
                {actionBusy ? "در حال انجام..." : bidAction.kind === "edit" ? "ذخیره تغییرات" : "حذف پیشنهاد"}
              </button>
            </div>
          </form>
        </dialog>
      )}
    </DashboardLayout>
  );
}
