
"use client";

import { useEffect, useMemo, useState } from "react";

import {
  listExecutors,
  type AdminExecutor,
} from "@/lib/admin-api";

import {
  errorText,
  date,
  number,
  Status,
} from "@/components/admin/shared";

import styles from "./Executors.module.css";

export default function ExecutorsPage() {
  const [items, setItems] = useState<AdminExecutor[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const [query, setQuery] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function loadExecutors() {
      setLoading(true);
      setError("");

      try {
        const result = await listExecutors(controller.signal);

        if (!controller.signal.aborted) {
          setItems(result);
        }
      } catch (e) {
        if (!controller.signal.aborted) {
          setError(errorText(e));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadExecutors();

    return () => controller.abort();
  }, [retry]);

  const rows = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();

    if (!normalizedQuery) return items ?? [];

    return (items ?? []).filter((item) =>
      `${item.full_name} ${item.phone} ${item.service_area_city}`
        .toLowerCase()
        .includes(normalizedQuery)
    );
  }, [items, query]);

  const totalExecutors = items?.length ?? 0;

  const totalActiveTasks = (items ?? []).reduce(
    (total, item) => total + (item.active_tasks_count ?? 0),
    0
  );

  function refreshExecutors() {
    setItems(null);
    setError("");
    setRetry((current) => current + 1);
  }

  function clearSearch() {
    setQuery("");
  }

  return (
    <main className={styles.page}>
      <div className={styles.container}>
        {/* عنوان و جستجو */}
        <div className={styles.topRow}>
          <div className={styles.heading}>
            <h1>مجریان تأیید شده</h1>
            <p>
              مشاهده و مدیریت اطلاعات مجریان تأییدشده سامانه
            </p>
          </div>

          <div className={styles.searchForm}>
            <input
              type="search"
              placeholder="جستجو بر اساس نام، تلفن یا شهر..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="جستجوی مجری"
            />

            <span className={styles.searchIcon} aria-hidden="true">
              ⌕
            </span>
          </div>
        </div>

        {/* آمار و به‌روزرسانی */}
        <div className={styles.controlsRow}>
          <section
            className={styles.stats}
            aria-label="خلاصه وضعیت مجریان"
          >
            <div className={styles.statCard}>
              <span className={styles.statIcon} aria-hidden="true">
                ♙
              </span>

              <div className={styles.statText}>
                <strong>
                  {items ? number(totalExecutors) : "—"}
                </strong>
                <small>مجریان تأیید شده</small>
              </div>
            </div>

            <div className={styles.statCard}>
              <span
                className={`${styles.statIcon} ${styles.activeIcon}`}
                aria-hidden="true"
              >
                ◷
              </span>

              <div className={styles.statText}>
                <strong>
                  {items ? number(totalActiveTasks) : "—"}
                </strong>
                <small>کارهای فعال مجریان</small>
              </div>
            </div>
          </section>

          <div className={styles.actionPanel}>
            <span className={styles.actionDescription}>
              آخرین اطلاعات مجریان را دریافت کنید.
            </span>

            <button
              type="button"
              className={styles.refreshButton}
              onClick={refreshExecutors}
              disabled={loading}
            >
              <span aria-hidden="true">↻</span>
              به‌روزرسانی
            </button>
          </div>
        </div>

        {/* جدول مجریان */}
        <section className={styles.tableCard}>
          {loading ? (
            <div className={styles.message} role="status">
              <span className={styles.spinner} />
              در حال دریافت اطلاعات مجریان...
            </div>
          ) : error ? (
            <div className={styles.message} role="alert">
              <p>{error}</p>

              <button
                className="vaka-primary-button"
                onClick={refreshExecutors}
              >
                تلاش مجدد
              </button>
            </div>
          ) : !rows.length ? (
            <div className={styles.empty}>
              <span aria-hidden="true">♙</span>

              <h3>
                {query.trim()
                  ? "مجری موردنظر یافت نشد"
                  : "مجری تأییدشده‌ای وجود ندارد"}
              </h3>

              <p>
                {query.trim()
                  ? "عبارت جستجو را تغییر دهید یا فیلتر را پاک کنید."
                  : "در حال حاضر اطلاعاتی برای نمایش وجود ندارد."}
              </p>

              {query.trim() && (
                <button
                  className="vaka-secondary-button"
                  onClick={clearSearch}
                >
                  پاک کردن جستجو
                </button>
              )}
            </div>
          ) : (
            <>
              <div className={styles.tableHeader}>
                <h2>فهرست مجریان</h2>

                <span className={styles.totalPill}>
                  {number(rows.length)} مجری
                </span>
              </div>

              <div className={styles.tableScroll}>
                <table>
                  <thead>
                    <tr>
                      <th>نام مجری</th>
                      <th>شماره تلفن</th>
                      <th>شهر</th>
                      <th>وضعیت</th>
                      <th>کارهای فعال / تکمیل‌شده</th>
                      <th>تاریخ تأیید</th>
                    </tr>
                  </thead>

                  <tbody>
                    {rows.map((item) => (
                      <tr key={item.executor_profile_id}>
                        <td>
                          <strong>{item.full_name || "—"}</strong>
                        </td>

                        <td dir="ltr">{item.phone || "—"}</td>

                        <td>{item.service_area_city || "—"}</td>

                        <td>
                          <Status status={item.verification_status} />
                        </td>

                        <td>
                          <strong>
                            {number(item.active_tasks_count)} /{" "}
                            {number(item.completed_tasks_count)}
                          </strong>
                        </td>

                        <td>{date(item.approved_at)}</td>

                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
