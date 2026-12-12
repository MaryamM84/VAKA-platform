
"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";

import {
  getDispute,
  startDisputeReview,
  submitDisputeDecision,
  type Dispute,
  type DisputeDecision,
  type DisputeEvidence,
  type ExpenseClaim,
} from "@/lib/dispute-api";

import { date, number, errorText } from "@/components/admin/shared";
import styles from "../Disputes.module.css";

const statusLabels: Record<string, string> = {
  OPEN: "باز",
  UNDER_REVIEW: "در حال بررسی",
  DECIDED: "تصمیم‌گیری شده",
  CLOSED: "بسته شده",

  IN_PROGRESS: "در حال انجام",
  SUBMITTED: "تحویل داده شده",
  COMPLETED: "تکمیل شده",
  CANCELLED: "لغو شده",

  RESERVED: "رزرو شده",
  DISPUTED: "دارای شکایت",
  RELEASED: "آزاد شده",
  REFUNDED: "بازپرداخت شده",
};

const reasonLabels: Record<string, string> = {
  QUALITY: "کیفیت نامناسب",
  DEADLINE: "تأخیر در انجام کار",
  COMMUNICATION: "مشکل در ارتباط",
  INCOMPLETE: "انجام ناقص کار",
  NOT_AS_DESCRIBED: "عدم تطابق با توضیحات کار",
  OTHER: "سایر موارد",
};

const escrowStatusLabels: Record<string, string> = {
  HELD: "در امانت نگهداری می‌شود",
  RESERVED: "رزرو شده",
  DISPUTED: "درگیر شکایت",
  RELEASED: "آزاد شده",
  REFUNDED: "بازپرداخت شده",
};

const decisionLabels: Record<DisputeDecision, string> = {
  FULL_RELEASE: "بازگشت کل مبلغ به مجری",
  FULL_REFUND: "بازگشت کل مبلغ به کارفرما",
  PARTIAL_SETTLEMENT: "تقسیم مبلغ بین کارفرما و مجری",
};

function disputeErrorText(error: unknown): string {
  const candidate = error as {
    status?: number;
    statusCode?: number;
    response?: { status?: number };
    message?: string;
  };

  const message = errorText(error);

  const status =
    candidate?.status ??
    candidate?.statusCode ??
    candidate?.response?.status;

  if (
    status === 403 ||
    /403|forbidden|permission|اجازه انجام|دسترسی ندارید/i.test(message)
  ) {
    return "شما مجوز شروع بررسی این پرونده را ندارید. دسترسی نقش کاربر و مجوزهای API داوری باید در بک‌اند بررسی شود.";
  }

  if (status === 401) {
    return "نشست ورود معتبر نیست یا توکن منقضی شده است. دوباره وارد حساب شوید.";
  }

  return message;
}

function Info({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className={styles.infoItem}>
      <span>{label}</span>
      <strong>{value || "—"}</strong>
    </div>
  );
}

function FileLink({ name, url }: { name: string; url: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={styles.fileLink}
    >
      <span>{name}</span>
      <span>مشاهده فایل</span>
    </a>
  );
}

export default function DisputeDetailPage() {
  const params = useParams<{ disputeId: string }>();
  const router = useRouter();
  const disputeId = params.disputeId;

  const [data, setData] = useState<Dispute | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [busy, setBusy] = useState(false);

  const [decision, setDecision] =
    useState<DisputeDecision>("PARTIAL_SETTLEMENT");

  const [releaseAmount, setReleaseAmount] = useState("");
  const [refundAmount, setRefundAmount] = useState("");
  const [decisionReason, setDecisionReason] = useState("");

  const [notice, setNotice] = useState("");
  const [actionError, setActionError] = useState("");

  const loadData = useCallback(
    async (signal: AbortSignal) => {
      setLoading(true);
      setError("");

      try {
        const result = await getDispute(disputeId, signal);

        if (!signal.aborted) {
          setData(result);

          setReleaseAmount((current) =>
            current === ""
              ? String(Math.floor(result.held_amount / 2))
              : current
          );

          setRefundAmount((current) =>
            current === ""
              ? String(
                  result.held_amount -
                    Math.floor(result.held_amount / 2)
                )
              : current
          );
        }
      } catch (e) {
        if (!signal.aborted) {
          setError(disputeErrorText(e));
        }
      } finally {
        if (!signal.aborted) {
          setLoading(false);
        }
      }
    },
    [disputeId]
  );

  useEffect(() => {
    const controller = new AbortController();

    Promise.resolve().then(() => {
      if (!controller.signal.aborted) {
        void loadData(controller.signal);
      }
    });

    return () => controller.abort();
  }, [loadData, retry]);

  async function refresh() {
    const result = await getDispute(disputeId);
    setData(result);
  }

  async function handleStartReview() {
    if (!data || busy || data.status !== "OPEN") return;

    setBusy(true);
    setActionError("");
    setNotice("");

    try {
      const result = await startDisputeReview(disputeId);

      setData(result);
      setNotice("پرونده با موفقیت وارد مرحله بررسی شد.");
    } catch (e) {
      setActionError(disputeErrorText(e));
    } finally {
      setBusy(false);
    }
  }

  function getAmounts() {
    if (!data) {
      return { release: 0, refund: 0 };
    }

    if (decision === "FULL_RELEASE") {
      return {
        release: data.held_amount,
        refund: 0,
      };
    }

    if (decision === "FULL_REFUND") {
      return {
        release: 0,
        refund: data.held_amount,
      };
    }

    return {
      release: releaseAmount === "" ? 0 : Number(releaseAmount),
      refund: refundAmount === "" ? 0 : Number(refundAmount),
    };
  }

  const amounts = getAmounts();

  const validPartial =
    Number.isSafeInteger(amounts.release) &&
    Number.isSafeInteger(amounts.refund) &&
    amounts.release >= 1 &&
    amounts.refund >= 1 &&
    amounts.release + amounts.refund === (data?.held_amount ?? 0);

  const validReason =
    decisionReason.trim().length >= 10 &&
    decisionReason.trim().length <= 5000;

  const canSubmit =
    Boolean(data) &&
    data?.status === "UNDER_REVIEW" &&
    validReason &&
    (decision !== "PARTIAL_SETTLEMENT" || validPartial);

  async function handleDecision(e: React.FormEvent) {
    e.preventDefault();

    if (!data || busy || !canSubmit) return;

    const confirmed = window.confirm(
      `آیا از ثبت تصمیم «${decisionLabels[decision]}» مطمئن هستید؟ این عملیات مالی نهایی است.`
    );

    if (!confirmed) return;

    setBusy(true);
    setActionError("");
    setNotice("");

    try {
      const payload = {
        decision,
        decision_reason: decisionReason.trim(),
        ...(decision === "PARTIAL_SETTLEMENT"
          ? {
              release_amount: amounts.release,
              refund_amount: amounts.refund,
            }
          : {}),
      };

      const result = await submitDisputeDecision(
        disputeId,
        payload
      );

      await refresh();

      setNotice(
        `تصمیم با موفقیت ثبت شد. مبلغ آزادسازی: ${number(
          result.release_amount
        )} و مبلغ بازگشت: ${number(result.refund_amount)} ${
          result.currency_code
        }`
      );
    } catch (e) {
      setActionError(disputeErrorText(e));
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <main className={`${styles.page} ${styles.refereePage}`}>
        <div className={styles.message}>
          در حال دریافت اطلاعات پرونده...
        </div>
      </main>
    );
  }

  if (error || !data) {
    return (
      <main className={`${styles.page} ${styles.refereePage}`}>
        <div className={styles.message} role="alert">
          {error || "پرونده پیدا نشد."}

          <button
            onClick={() => setRetry((n) => n + 1)}
            className="vaka-primary-button"
          >
            تلاش مجدد
          </button>

          <Link href="/admin/disputes">
            بازگشت به فهرست
          </Link>
        </div>
      </main>
    );
  }

  const reportUrl =
    data.delivery?.evidence_urls?.[0] ??
    data.evidence?.[0]?.url ??
    "";

  return (
    <main className={`${styles.page} ${styles.refereePage}`}>
      <div className={`${styles.container} ${styles.refereeContainer}`}>
        <header className={styles.refereeHeader}>
          <div className={styles.breadcrumb}>
            <Link href="/">خانه</Link>
            <span>‹</span>
            <Link href="/admin/disputes">داوری</Link>
            <span>‹</span>
            <span>بررسی شکایت و ثبت تصمیم داور</span>
          </div>

          <div className={styles.refereeTitleRow}>
            <span className={styles.titleIcon} aria-hidden="true">
              ⚖
            </span>

            <div className={styles.refereeTitleText}>
              <h1>بررسی شکایت و ثبت تصمیم داور</h1>
              <p>
                پس از بررسی مدارک و توضیحات شکایت، نوع تصمیم و مبلغ تسویه را
                مشخص کنید.
              </p>
            </div>
          </div>
        </header>

        <section
          className={`vaka-card ${styles.refereeCard} ${styles.caseCard}`}
        >
          <h2 className={styles.cardHeading}>
            <span className={styles.headingIcon}>▤</span>
            اطلاعات پرونده
          </h2>

          <div className={styles.caseLayout}>
            <div className={styles.caseRight}>
              <div
                className={`${styles.caseDescription} ${styles.caseReason}`}
              >
                <span>دلیل شکایت</span>
                <strong>
                  {reasonLabels[data.reason_code] || data.reason_code}
                </strong>
              </div>

              <div className={styles.caseDescription}>
                <span>توضیحات شکایت</span>
                <p>{data.description || data.subject}</p>
              </div>
            </div>

            <div className={styles.caseMiddle}>
              <Info label="عنوان تسک" value={data.task_title} />

              <div className={styles.casePair}>
                <Info label="کارفرما" value={data.employer_name} />
                <Info label="مجری" value={data.executor_name} />
              </div>

              <div className={styles.casePair}>
                <Info
                  label="وضعیت امانت"
                  value={
                    escrowStatusLabels[data.escrow_status] ||
                    statusLabels[data.escrow_status] ||
                    data.escrow_status
                  }
                />

                <Info
                  label="تاریخ ثبت شکایت"
                  value={date(data.created_at)}
                />
              </div>
            </div>

            <div className={styles.reportPanel}>
              <div className={styles.reportPanelTitle}>
                گزارش انجام کار
              </div>

              <a
                className={styles.reportPreview}
                href={reportUrl || undefined}
                target={reportUrl ? "_blank" : undefined}
                rel={reportUrl ? "noopener noreferrer" : undefined}
                aria-label="مشاهده گزارش کار"
              >
                <span aria-hidden="true">▧</span>

                <small>
                  {reportUrl
                    ? "مشاهده پیش‌نمایش گزارش"
                    : "گزارشی بارگذاری نشده است"}
                </small>
              </a>

              {reportUrl ? (
                <a
                  className={styles.reportButton}
                  href={reportUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  مشاهده گزارش کار
                </a>
              ) : (
                <span
                  className={`${styles.reportButton} ${styles.reportButtonDisabled}`}
                >
                  گزارشی ثبت نشده است
                </span>
              )}
            </div>
          </div>

          {data.delivery?.summary && (
            <div className={styles.reportSummary}>
              <strong>خلاصه گزارش مجری</strong>
              <p>{data.delivery.summary}</p>
            </div>
          )}

          {(data.evidence ?? []).length > 0 && (
            <div className={styles.evidenceArea}>
              <strong>مدارک پیوست شکایت</strong>

              <div className={styles.fileList}>
                {(data.evidence ?? []).map(
                  (item: DisputeEvidence) => (
                    <FileLink
                      key={item.evidence_id}
                      name={item.file_name}
                      url={item.url}
                    />
                  )
                )}
              </div>
            </div>
          )}

          {(data.purchase_receipt_claims ?? []).length > 0 && (
            <div className={styles.evidenceArea}>
              <strong>رسیدهای خرید و هزینه‌ها</strong>

              {(data.purchase_receipt_claims ?? []).map(
                (claim: ExpenseClaim) => (
                  <div
                    key={claim.claim_id}
                    className={styles.receiptItem}
                  >
                    <span>
                      {claim.description || "درخواست هزینه"}
                    </span>

                    <strong>
                      {number(claim.amount_irr)} {claim.currency_code}
                    </strong>

                    {(claim.receipts ?? []).map((receipt) =>
                      receipt.url ? (
                        <FileLink
                          key={receipt.receipt_id}
                          name={`رسید ${receipt.receipt_id.slice(0, 8)}`}
                          url={receipt.url}
                        />
                      ) : null
                    )}
                  </div>
                )
              )}
            </div>
          )}
        </section>

        {data.status === "OPEN" && (
          <div className={styles.reviewNotice}>
            <p>
              این پرونده هنوز وارد مرحله بررسی نشده است. برای فعال شدن فرم
              تصمیم‌گیری، ابتدا بررسی پرونده را آغاز کنید.
            </p>

            <button
              className="vaka-primary-button"
              disabled={busy}
              onClick={handleStartReview}
            >
              {busy ? "در حال ثبت..." : "شروع بررسی پرونده"}
            </button>

            {actionError && (
              <p role="alert" className={styles.error}>
                {actionError}
              </p>
            )}
          </div>
        )}

        {data.status === "UNDER_REVIEW" ? (
          <form onSubmit={handleDecision} className={styles.decisionForm}>
            <section
              className={`vaka-card ${styles.refereeCard} ${styles.settlementCard}`}
            >
              <h2 className={styles.cardHeading}>
                <span className={styles.headingIcon}>▣</span>
                <span>تعیین مبلغ تسویه</span>

                <span className={styles.totalPill}>
                  مبلغ کل: {number(data.held_amount)} {data.currency_code}
                </span>
              </h2>

              <div className={styles.amountGrid}>
                <label>
                  مبلغ قابل آزادسازی برای مجری

                  <div className={styles.amountInputWrap}>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      value={
                        decision === "PARTIAL_SETTLEMENT"
                          ? releaseAmount
                          : String(amounts.release)
                      }
                      onChange={(e) =>
                        setReleaseAmount(e.target.value)
                      }
                      disabled={
                        decision !== "PARTIAL_SETTLEMENT" || busy
                      }
                      required={decision === "PARTIAL_SETTLEMENT"}
                    />

                    <span>
                      {data.currency_code === "IRR"
                        ? "تومان"
                        : data.currency_code}
                    </span>
                  </div>
                </label>

                <label>
                  مبلغ قابل بازگشت به کارفرما

                  <div className={styles.amountInputWrap}>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      value={
                        decision === "PARTIAL_SETTLEMENT"
                          ? refundAmount
                          : String(amounts.refund)
                      }
                      onChange={(e) =>
                        setRefundAmount(e.target.value)
                      }
                      disabled={
                        decision !== "PARTIAL_SETTLEMENT" || busy
                      }
                      required={decision === "PARTIAL_SETTLEMENT"}
                    />

                    <span>
                      {data.currency_code === "IRR"
                        ? "تومان"
                        : data.currency_code}
                    </span>
                  </div>
                </label>
              </div>

              <div className={styles.decisionOptions}>
                {(
                  [
                    "FULL_REFUND",
                    "PARTIAL_SETTLEMENT",
                    "FULL_RELEASE",
                  ] as DisputeDecision[]
                ).map((value) => (
                  <label
                    key={value}
                    className={
                      decision === value
                        ? styles.decisionChoiceSelected
                        : styles.decisionChoice
                    }
                  >
                    <input
                      type="radio"
                      name="decision"
                      value={value}
                      checked={decision === value}
                      onChange={() => setDecision(value)}
                      disabled={busy}
                    />

                    <span>{decisionLabels[value]}</span>
                  </label>
                ))}
              </div>

              {decision === "PARTIAL_SETTLEMENT" && (
                <p
                  className={
                    validPartial ? styles.valid : styles.invalid
                  }
                >
                  {validPartial
                    ? "مجموع مبالغ با مبلغ امانت برابر است."
                    : "مجموع مبالغ باید دقیقاً برابر مبلغ امانت باشد و هر دو مبلغ مثبت باشند."}
                </p>
              )}
            </section>

            <section
              className={`vaka-card ${styles.refereeCard} ${styles.decisionReasonCard}`}
            >
              <h2 className={styles.cardHeading}>
                <span className={styles.headingIcon}>ⓘ</span>
                دلیل تصمیم داور
              </h2>

              <div className={styles.reasonLayout}>
                <div className={styles.reasonHint}>
                  <span aria-hidden="true">ⓘ</span>
                  <p>
                    پس از ثبت نهایی، امکان تغییر تصمیم وجود ندارد و تسویه
                    حساب به‌صورت خودکار انجام می‌شود.
                  </p>
                </div>

                <label className={styles.reasonField}>
                  <span className={styles.srOnly}>
                    دلیل تصمیم داور
                  </span>

                  <textarea
                    value={decisionReason}
                    onChange={(e) =>
                      setDecisionReason(e.target.value)
                    }
                    minLength={10}
                    maxLength={5000}
                    required
                    disabled={busy}
                    placeholder="دلیل خود را برای تصمیم ثبت کنید..."
                  />
                </label>
              </div>
            </section>

            {actionError && (
              <p role="alert" className={styles.error}>
                {actionError}
              </p>
            )}

            {notice && (
              <p role="status" className={styles.success}>
                {notice}
              </p>
            )}

            <div className={styles.refereeActions}>
              <button
                type="button"
                className="vaka-secondary-button"
                onClick={() => router.push("/admin/disputes")}
                disabled={busy}
              >
                انصراف
              </button>

              <button
                type="submit"
                className="vaka-primary-button"
                disabled={busy || !canSubmit}
              >
                {busy ? "در حال ثبت تصمیم..." : "ثبت تصمیم نهایی"}
              </button>
            </div>
          </form>
        ) : (
          <section
            className={`vaka-card ${styles.refereeCard} ${styles.resultCard}`}
          >
            <h2 className={styles.cardHeading}>نتیجه داوری</h2>

            {data.decision ? (
              <>
                <div className={styles.infoGrid}>
                  <Info
                    label="تصمیم ثبت‌شده"
                    value={decisionLabels[data.decision]}
                  />

                  <Info
                    label="مبلغ آزادسازی"
                    value={`${number(data.release_amount)} ${data.currency_code}`}
                  />

                  <Info
                    label="مبلغ بازگشت"
                    value={`${number(data.refund_amount)} ${data.currency_code}`}
                  />

                  <Info
                    label="تاریخ تصمیم"
                    value={date(data.decided_at)}
                  />
                </div>

                <div className={styles.reportSummary}>
                  <strong>دلیل تصمیم</strong>
                  <p>{data.decision_reason}</p>
                </div>
              </>
            ) : (
              <p className={styles.muted}>
                این پرونده هنوز وارد مرحله بررسی نشده است.
              </p>
            )}

            {actionError && (
              <p role="alert" className={styles.error}>
                {actionError}
              </p>
            )}

            {notice && (
              <p role="status" className={styles.success}>
                {notice}
              </p>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
