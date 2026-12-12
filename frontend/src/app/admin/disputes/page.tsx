
"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import {
  getDisputes,
  type Dispute,
  type DisputeListResponse,
  type DisputeStatus,
} from "@/lib/dispute-api";

import { date, number, errorText } from "@/components/admin/shared";

import styles from "./Disputes.module.css";

const statusLabels: Record<DisputeStatus, string> = {
  OPEN: "در انتظار داوری",
  UNDER_REVIEW: "در حال بررسی",
  DECIDED: "تصمیم‌گیری شده",
  CLOSED: "بسته شده",
};

function StatusBadge({ status }: { status: DisputeStatus }) {
  return (
    <span className={`${styles.badge} ${styles[status]}`}>
      {statusLabels[status]}
    </span>
  );
}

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
    return "حساب شما وارد پنل ادمین شده است، اما API داوری دسترسی جداگانه نقش داور (ARBITER) را بررسی می‌کند. برای رفع خطا باید نقش ARBITER به همین کاربر در بک‌اند اختصاص داده شود؛ ادمین بودن به‌تنهایی این مجوز را ایجاد نمی‌کند.";
  }

  if (status === 401) {
    return "نشست ورود معتبر نیست یا توکن منقضی شده است. یک‌بار خارج شوید و دوباره وارد شوید.";
  }

  return message;
}

export default function DisputesPage() {
  const [data, setData] = useState<DisputeListResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("ALL");

  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [retry, setRetry] = useState(0);

  const loadData = useCallback(
    async (signal: AbortSignal) => {
      setLoading(true);
      setError("");

      try {
        const result = await getDisputes(
          page,
          status,
          search,
          signal
        );

        if (!signal.aborted) {
          setData(result);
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
    [page, status, search]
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

  const summary = data?.summary;

  const dateRangeLabel = `بازه زمانی: از ${
    dateFrom ? dateFrom.replaceAll("-", "/") : "..."
  } تا ${dateTo ? dateTo.replaceAll("-", "/") : "..."}`;

  const filteredResults = (data?.results ?? []).filter((item) => {
    if (!dateFrom && !dateTo) return true;

    const created = new Date(item.created_at);

    if (Number.isNaN(created.getTime())) return true;

    if (dateFrom && created < new Date(`${dateFrom}T00:00:00`)) {
      return false;
    }

    if (dateTo && created > new Date(`${dateTo}T23:59:59`)) {
      return false;
    }

    return true;
  });

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
  }

  function clearFilters() {
    setSearchInput("");
    setSearch("");
    setStatus("ALL");
    setDateFrom("");
    setDateTo("");
    setPage(1);
  }

  return (
    <main className={styles.page}>
      <div className={styles.container}>
        <div className={styles.topRow}>
          <div className={styles.heading}>
            <h1>فهرست شکایت‌ها</h1>
            <p>مدیریت و بررسی شکایت‌های ثبت‌شده در سامانه</p>
          </div>

          <form className={styles.searchForm} onSubmit={handleSearch}>
            <input
              type="search"
              placeholder="جستجو بر اساس شناسه یا عنوان تسک..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              aria-label="جستجو بر اساس شناسه یا عنوان تسک"
            />

            <button type="submit" aria-label="جستجو" title="جستجو">
              ⌕
            </button>
          </form>
        </div>

        <div className={styles.controlsRow}>
          <section
            className={styles.stats}
            aria-label="خلاصه وضعیت شکایت‌ها"
          >
            <div className={styles.statCard}>
              <span className={styles.statIcon} aria-hidden="true">
                ▤
              </span>

              <div className={styles.statText}>
                <strong>{summary ? number(summary.total) : "—"}</strong>
                <small>همه شکایت‌ها</small>
              </div>
            </div>

            <div className={styles.statCard}>
              <span
                className={`${styles.statIcon} ${styles.waitingIcon}`}
                aria-hidden="true"
              >
                ◷
              </span>

              <div className={styles.statText}>
                <strong>{summary ? number(summary.open) : "—"}</strong>
                <small>در انتظار داوری</small>
              </div>
            </div>
          </section>

          <div className={styles.filterPanel}>
            <div className={styles.dateRange}>
              <span className={styles.calendarIcon} aria-hidden="true">
                ▦
              </span>

              <span className={styles.dateRangeText}>
                {dateRangeLabel}
              </span>

              <label
                className={`${styles.dateInputHitArea} ${styles.dateFromHitArea}`}
              >
                <span className={styles.srOnly}>
                  انتخاب تاریخ شروع بازه
                </span>

                <input
                  type="date"
                  value={dateFrom}
                  onChange={(e) => {
                    setDateFrom(e.target.value);
                    setPage(1);
                  }}
                />
              </label>

              <label
                className={`${styles.dateInputHitArea} ${styles.dateToHitArea}`}
              >
                <span className={styles.srOnly}>
                  انتخاب تاریخ پایان بازه
                </span>

                <input
                  type="date"
                  value={dateTo}
                  onChange={(e) => {
                    setDateTo(e.target.value);
                    setPage(1);
                  }}
                />
              </label>
            </div>

            <label className={styles.selectWrap}>
              <span className={styles.srOnly}>وضعیت شکایت</span>

              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPage(1);
                }}
              >
                <option value="ALL">وضعیت شکایت: همه موارد</option>
                <option value="OPEN">در انتظار داوری</option>
                <option value="UNDER_REVIEW">در حال بررسی</option>
                <option value="DECIDED">تصمیم‌گیری شده</option>
                <option value="CLOSED">بسته شده</option>
              </select>
            </label>

            <button
              type="button"
              className={styles.clearButton}
              onClick={clearFilters}
            >
              ↻ <span>پاک کردن فیلترها</span>
            </button>
          </div>
        </div>

        <section className={styles.tableCard}>
          {loading ? (
            <div className={styles.message} role="status">
              <span className={styles.spinner} />
              در حال دریافت شکایت‌ها...
            </div>
          ) : error ? (
            <div className={styles.message} role="alert">
              <p>{error}</p>

              <button
                className="vaka-primary-button"
                onClick={() => {
                  setData(null);
                  setRetry((n) => n + 1);
                }}
              >
                تلاش مجدد
              </button>
            </div>
          ) : !filteredResults.length ? (
            <div className={styles.empty}>
              <span>▤</span>
              <h3>شکایتی یافت نشد</h3>
              <p>در حال حاضر پرونده‌ای با این مشخصات وجود ندارد.</p>

              <button
                className="vaka-secondary-button"
                onClick={clearFilters}
              >
                حذف فیلترها
              </button>
            </div>
          ) : (
            <>
              <div className={styles.tableScroll}>
                <table>
                  <thead>
                    <tr>
                      <th>شناسه</th>
                      <th>عنوان تسک</th>
                      <th>کارفرما</th>
                      <th>مجری</th>
                      <th>تاریخ ثبت</th>
                      <th>مبلغ اختلاف</th>
                      <th>وضعیت</th>
                      <th>عملیات</th>
                    </tr>
                  </thead>

                  <tbody>
                    {filteredResults.map((item: Dispute) => (
                      <tr key={item.dispute_id}>
                        <td>
                          <strong
                            dir="ltr"
                            title={item.dispute_id}
                          >
                            {item.dispute_id.slice(0, 8)}…
                          </strong>
                        </td>

                        <td>{item.task_title || "—"}</td>
                        <td>{item.employer_name || "—"}</td>
                        <td>{item.executor_name || "—"}</td>
                        <td>{date(item.created_at)}</td>

                        <td>
                          <strong>
                            {number(item.held_amount)} تومان
                          </strong>
                        </td>

                        <td>
                          <StatusBadge status={item.status} />
                        </td>

                        <td>
                          <Link
                            className={styles.detailLink}
                            href={`/admin/disputes/${item.dispute_id}`}
                          >
                            <span aria-hidden="true">◉</span>
                            {" "}مشاهده جزئیات
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <footer className={styles.pagination}>
                <span>
                  نمایش {number((page - 1) * 10 + 1)} تا{" "}
                  {number(Math.min(page * 10, data?.count ?? 0))} از{" "}
                  {number(data?.count ?? 0)} مورد
                </span>

                <div>
                  <button
                    disabled={!data?.previous || page === 1}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    ‹
                  </button>

                  <span>{number(page)}</span>

                  <button
                    disabled={!data?.next}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    ›
                  </button>
                </div>
              </footer>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
