"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";

import {
  ADMIN_PATH,
  listAllApplications,
  type VerificationApplication,
} from "@/lib/admin-api";

import {
  Avatar,
  Status,
  date,
  number,
  errorText,
} from "@/components/admin/shared";

import styles from "./WorkerVerifications.module.css";

const PAGE_SIZE = 5;

const FILTERS = [
  ["ALL", "همه درخواست‌ها"],
  ["PENDING", "در انتظار بررسی"],
  ["APPROVED", "تأیید شده"],
  ["REJECTED", "رد شده"],
] as const;

export default function Page() {
  const [items, setItems] = useState<VerificationApplication[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);

  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("ALL");
  const [newest, setNewest] = useState(true);
  const [page, setPage] = useState(1);

  useEffect(() => {
    const controller = new AbortController();

    async function loadApplications() {
      setLoading(true);
      setError("");

      try {
        const result = await listAllApplications(controller.signal);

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

    void loadApplications();

    return () => controller.abort();
  }, [retry]);

  const normalize = (value: string) =>
    value
      .toLowerCase()
      .replace(/ي/g, "ی")
      .replace(/ك/g, "ک")
      .trim();

  const filtered = useMemo(() => {
    return (items ?? [])
      .filter((item) => {
        const matchesStatus =
          filter === "ALL" || item.verification_status === filter;

        const searchableText = normalize(
          `${item.applicant.full_name} ${item.executor_profile_id} ${item.applicant.phone}`
        );

        return matchesStatus && searchableText.includes(normalize(query));
      })
      .sort((a, b) => {
        const firstDate =
          Date.parse(a.application_submitted_at ?? "") || 0;

        const secondDate =
          Date.parse(b.application_submitted_at ?? "") || 0;

        return newest
          ? secondDate - firstDate
          : firstDate - secondDate;
      });
  }, [items, filter, query, newest]);

  const total = items?.length ?? 0;

  const pending = (items ?? []).filter(
    (item) => item.verification_status === "PENDING"
  ).length;

  const approved = (items ?? []).filter(
    (item) => item.verification_status === "APPROVED"
  ).length;

  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const start = (current - 1) * PAGE_SIZE;

  const visibleItems = filtered.slice(start, start + PAGE_SIZE);

  function refresh() {
    setItems(null);
    setError("");
    setPage(1);
    setRetry((value) => value + 1);
  }

  function changeFilter(value: string) {
    setFilter(value);
    setPage(1);
  }

  function changeQuery(value: string) {
    setQuery(value);
    setPage(1);
  }

  return (
    <main className={styles.page}>
      <div className={styles.container}>

        {/* عنوان و جستجو */}
        <div className={styles.topRow}>
          <div className={styles.heading}>
            <h1>بررسی درخواست‌های احراز هویت</h1>
            <p>
              مشاهده، بررسی و مدیریت درخواست‌های احراز هویت مجریان
            </p>
          </div>

          <div className={styles.searchForm}>
            <input
              type="search"
              placeholder="جستجو بر اساس نام، شماره تماس یا شناسه..."
              value={query}
              onChange={(event) => changeQuery(event.target.value)}
              aria-label="جستجوی درخواست"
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
            aria-label="آمار درخواست‌های احراز هویت"
          >
            <div className={styles.statCard}>
              <span className={styles.statIcon}>▤</span>

              <div className={styles.statText}>
                <strong>{items ? number(total) : "—"}</strong>
                <small>کل درخواست‌ها</small>
              </div>
            </div>

            <div className={styles.statCard}>
              <span className={styles.statIcon}>◷</span>

              <div className={styles.statText}>
                <strong>{items ? number(pending) : "—"}</strong>
                <small>در انتظار بررسی</small>
              </div>
            </div>

            <div className={styles.statCard}>
              <span className={styles.statIcon}>✓</span>

              <div className={styles.statText}>
                <strong>{items ? number(approved) : "—"}</strong>
                <small>تأیید شده</small>
              </div>
            </div>
          </section>

          <div className={styles.actionPanel}>
            <span className={styles.actionDescription}>
              آخرین درخواست‌های ثبت‌شده را دریافت کنید.
            </span>

            <button
              type="button"
              className={styles.refreshButton}
              onClick={refresh}
              disabled={loading}
            >
              <span aria-hidden="true">↻</span>
              به‌روزرسانی
            </button>
          </div>
        </div>

        {/* جدول درخواست‌ها */}
        <section className={styles.tableCard}>

          {/* عنوان، فیلترها، مرتب‌سازی و تعداد در یک ردیف */}
          <div className={styles.tableHeader}>
            <h2>فهرست درخواست‌ها</h2>

            <div className={styles.headerFilters}>
              <div className={styles.filters}>
                {FILTERS.map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={filter === value}
                    onClick={() => changeFilter(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <div className={styles.headerActions}>
              <select
                aria-label="ترتیب نمایش درخواست‌ها"
                value={newest ? "new" : "old"}
                onChange={(event) => {
                  setNewest(event.target.value === "new");
                  setPage(1);
                }}
              >
                <option value="new">جدیدترین ابتدا</option>
                <option value="old">قدیمی‌ترین ابتدا</option>
              </select>

              <span className={styles.totalPill}>
                {number(filtered.length)} درخواست
              </span>
            </div>
          </div>

          {/* وضعیت دریافت اطلاعات */}
          {loading ? (
            <div className={styles.message} role="status">
              <span className={styles.spinner} />
              در حال دریافت درخواست‌ها...
            </div>
          ) : error ? (
            <div className={styles.message} role="alert">
              <p>{error}</p>

              <button
                type="button"
                className={styles.refreshButton}
                onClick={refresh}
              >
                تلاش مجدد
              </button>
            </div>
          ) : !filtered.length ? (
            <div className={styles.empty}>
              <span aria-hidden="true">▤</span>

              <h3>
                {query.trim() || filter !== "ALL"
                  ? "درخواستی یافت نشد"
                  : "درخواستی ثبت نشده است"}
              </h3>

              <p>
                عبارت جستجو یا فیلتر انتخاب‌شده را تغییر دهید.
              </p>

              {(query.trim() || filter !== "ALL") && (
                <button
                  type="button"
                  className={styles.clearButton}
                  onClick={() => {
                    setQuery("");
                    setFilter("ALL");
                    setPage(1);
                  }}
                >
                  پاک کردن فیلترها
                </button>
              )}
            </div>
          ) : (
            <>
              {/* محتوای جدول */}
              <div className={styles.tableScroll}>
                <table>
                  <thead>
                    <tr>
                      <th>مجری</th>
                      <th>شناسه درخواست</th>
                      <th>تاریخ ارسال</th>
                      <th>وضعیت</th>
                      <th>عملیات</th>
                    </tr>
                  </thead>

                  <tbody>
                    {visibleItems.map((item) => (
                      <tr key={item.executor_profile_id}>
                        <td>
                          <div className={styles.person}>
                            <Avatar name={item.applicant.full_name} />

                            <strong>
                              {item.applicant.full_name || "بدون نام"}
                            </strong>
                          </div>
                        </td>

                        <td>
                          <span
                            className={styles.identifier}
                            dir="ltr"
                            title={item.executor_profile_id}
                          >
                            {item.executor_profile_id.length > 8
                              ? `${item.executor_profile_id.slice(0, 8)}…`
                              : item.executor_profile_id}
                          </span>
                        </td>

                        <td>
                          {date(item.application_submitted_at)}
                        </td>

                        <td>
                          <Status status={item.verification_status} />
                        </td>

                        <td>
                          <Link
                            className={styles.detailLink}
                            href={`${ADMIN_PATH}/${encodeURIComponent(
                              item.executor_profile_id
                            )}`}
                          >
                            <span aria-hidden="true">◉</span>
                            مشاهده جزئیات
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* صفحه‌بندی */}
              <footer className={styles.pagination}>
                <div className={styles.paginationControls}>
                  <button
                    type="button"
                    disabled={current === 1}
                    onClick={() => setPage(current - 1)}
                    aria-label="صفحه قبل"
                  >
                    ‹
                  </button>

                  <span>
                    {number(current)} از {number(pages)}
                  </span>

                  <button
                    type="button"
                    disabled={current === pages}
                    onClick={() => setPage(current + 1)}
                    aria-label="صفحه بعد"
                  >
                    ›
                  </button>
                </div>

                <small>
                  نمایش {number(start + 1)} تا{" "}
                  {number(Math.min(start + PAGE_SIZE, filtered.length))}
                  {" "}از {number(filtered.length)} درخواست
                </small>
              </footer>
            </>
          )}
        </section>
      </div>
    </main>
  );
}