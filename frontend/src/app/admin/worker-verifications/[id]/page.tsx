"use client";

import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";

import {
  ADMIN_PATH,
  getApplication,
  getDocument,
  decideApplication,
  type VerificationDetail,
} from "@/lib/admin-api";

import type { VerificationDocument } from "@/lib/verification-api";

import {
  Avatar,
  Status,
  date,
  errorText,
} from "@/components/admin/shared";

import styles from "./VerificationDetail.module.css";

function DocumentCard({
  id,
  document,
}: {
  id: string;
  document: VerificationDocument;
}) {
  const [image, setImage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const dialog = useRef<HTMLDialogElement>(null);
  const controllerRef = useRef<AbortController | null>(null);

  const title =
    document.document_type === "NATIONAL_CARD_FRONT"
      ? "روی کارت ملی"
      : document.document_type === "NATIONAL_CARD_BACK"
        ? "پشت کارت ملی"
        : document.original_file_name;

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    return () => {
      if (image) {
        URL.revokeObjectURL(image);
      }
    };
  }, [image]);

  async function handleViewDocument() {
    if (loading) return;

    if (image) {
      dialog.current?.showModal();
      return;
    }

    setLoading(true);
    setError("");

    const controller = new AbortController();
    controllerRef.current = controller;

    try {
      const blob = await getDocument(
        id,
        document.document_id,
        controller.signal
      );

      if (controller.signal.aborted) return;

      const imageUrl = URL.createObjectURL(blob);

      setImage(imageUrl);

      requestAnimationFrame(() => {
        if (!controller.signal.aborted) {
          dialog.current?.showModal();
        }
      });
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

  return (
    <article className={styles.documentCard}>
      <div className={styles.documentPreview}>
        {image ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={image} alt={title} />
        ) : (
          <div className={styles.documentPlaceholder}>
            <span aria-hidden="true">▧</span>
            <p>
              {loading
                ? "در حال دریافت تصویر مدرک..."
                : error || "برای مشاهده تصویر کلیک کنید."}
            </p>
          </div>
        )}
      </div>

      <div className={styles.documentFooter}>
        <div>
          <strong>{title}</strong>
          <small>{document.original_file_name}</small>
        </div>

        <button
          type="button"
          className={styles.documentButton}
          disabled={loading}
          onClick={handleViewDocument}
        >
          <span aria-hidden="true">
            {loading ? "◌" : "◉"}
          </span>

          {loading
            ? "در حال دریافت..."
            : error
              ? "تلاش مجدد"
              : image
                ? "مشاهده مدرک"
                : "دریافت و مشاهده مدرک"}
        </button>
      </div>

      <dialog ref={dialog} className={styles.preview}>
        <button
          type="button"
          className={styles.close}
          aria-label="بستن"
          onClick={() => dialog.current?.close()}
        >
          ×
        </button>

        <h2>{title}</h2>

        {image && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={image} alt={title} />
        )}
      </dialog>
    </article>
  );
}

export default function Page() {
  const { id } = useParams<{ id: string }>();

  return <Detail key={id} id={id} />;
}

function Detail({ id }: { id: string }) {
  const [data, setData] = useState<VerificationDetail | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  const [reason, setReason] = useState("");
  const [action, setAction] = useState<"approve" | "reject">("approve");
  const [busy, setBusy] = useState(false);

  const [decisionError, setDecisionError] = useState("");
  const [notice, setNotice] = useState("");

  const modal = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    let active = true;

    getApplication(id)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((e) => {
        if (active) setError(errorText(e));
      });

    return () => {
      active = false;
    };
  }, [id, retry]);

  async function submit() {
    if (busy || !data || data.verification_status !== "PENDING") {
      return;
    }

    setBusy(true);
    setDecisionError("");

    try {
      const updated = await decideApplication(id, action, reason);

      setData(updated);
      modal.current?.close();

      setNotice(
        action === "approve"
          ? "درخواست با موفقیت تأیید شد."
          : "درخواست با موفقیت رد شد."
      );
    } catch (e) {
      setDecisionError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  function confirm(next: "approve" | "reject") {
    setDecisionError("");

    if (next === "reject" && !reason.trim()) {
      setNotice("برای رد درخواست، ابتدا دلیل رد را وارد کنید.");
      return;
    }

    setNotice("");
    setAction(next);
    modal.current?.showModal();
  }

  return (
    <main className={styles.page}>
      <div className={styles.container}>
        <header className={styles.topHeader}>
          <div className={styles.heading}>
            <h1>جزئیات درخواست احراز هویت</h1>
            <p>
              اطلاعات پروفایل، مدارک و وضعیت بررسی درخواست مجری
            </p>
          </div>

          <Link href={ADMIN_PATH} className={styles.backButton}>
            <span aria-hidden="true">→</span>
            بازگشت به فهرست
          </Link>
        </header>

        {error ? (
          <section className={styles.message} role="alert">
            <span className={styles.messageIcon}>!</span>
            <h2>دریافت اطلاعات با خطا مواجه شد</h2>
            <p>{error}</p>

            <button
              type="button"
              onClick={() => {
                setError("");
                setRetry((n) => n + 1);
              }}
            >
              تلاش مجدد
            </button>
          </section>
        ) : !data ? (
          <section className={styles.message} role="status">
            <span className={styles.spinner} />
            <p>در حال دریافت اطلاعات مجری...</p>
          </section>
        ) : (
          <>
            <section className={styles.summaryCard}>
              <div className={styles.summaryPerson}>
                <Avatar name={data.applicant.full_name} />

                <div>
                  <span className={styles.fieldLabel}>نام مجری</span>
                  <h2>{data.applicant.full_name || "بدون نام"}</h2>
                  <span className={styles.phone} dir="ltr">
                    {data.applicant.phone || "—"}
                  </span>
                </div>
              </div>

              <div className={styles.summaryDivider} />

              <div className={styles.summaryItem}>
                <span className={styles.fieldLabel}>شناسه درخواست</span>
                <strong className={styles.identifier} dir="ltr">
                  {id}
                </strong>
              </div>

              <div className={styles.summaryDivider} />

              <div className={styles.summaryStatus}>
                <span className={styles.fieldLabel}>وضعیت درخواست</span>
                <Status status={data.verification_status} />
                <small>
                  تاریخ ارسال: {date(data.application_submitted_at)}
                </small>
              </div>
            </section>

            <div className={styles.detailGrid}>
              <section className={styles.sectionCard}>
                <div className={styles.sectionHeader}>
                  <div className={styles.sectionIcon}>♙</div>
                  <div>
                    <h2>اطلاعات پروفایل مجری</h2>
                    <p>مشخصات ثبت‌شده در حساب کاربری</p>
                  </div>
                </div>

                <dl className={styles.infoList}>
                  <div>
                    <dt>نام و نام خانوادگی</dt>
                    <dd>{data.applicant.full_name || "—"}</dd>
                  </div>

                  <div>
                    <dt>نام کاربری</dt>
                    <dd>—</dd>
                  </div>

                  <div>
                    <dt>شماره تماس</dt>
                    <dd dir="ltr">
                      {data.applicant.phone || "—"}
                    </dd>
                  </div>

                  <div>
                    <dt>ایمیل</dt>
                    <dd dir="ltr">
                      {data.applicant.email || "—"}
                    </dd>
                  </div>

                  <div>
                    <dt>تاریخ ارسال درخواست</dt>
                    <dd>{date(data.application_submitted_at)}</dd>
                  </div>
                </dl>
              </section>

              <section className={styles.sectionCard}>
                <div className={styles.sectionHeader}>
                  <div className={styles.sectionIcon}>▧</div>
                  <div>
                    <h2>مدارک بارگذاری‌شده</h2>
                    <p>مدارک ارسال‌شده برای احراز هویت</p>
                  </div>

                  <span className={styles.documentCount}>
                    {data.documents.length} مدرک
                  </span>
                </div>

                {data.documents.length ? (
                  <div className={styles.documents}>
                    {data.documents.map((document) => (
                      <DocumentCard
                        key={document.document_id}
                        id={id}
                        document={document}
                      />
                    ))}
                  </div>
                ) : (
                  <div className={styles.noDocuments}>
                    <span>▧</span>
                    <p>مدرکی برای این درخواست ثبت نشده است.</p>
                  </div>
                )}
              </section>
            </div>

            <section className={styles.decisionCard}>
              <div className={styles.decisionHeader}>
                <div>
                  <h2>بررسی و تصمیم‌گیری</h2>
                  <p>
                    وضعیت نهایی بررسی درخواست احراز هویت را مشخص کنید.
                  </p>
                </div>
              </div>

              {data.verification_status === "PENDING" ? (
                <>
                  <label className={styles.reasonLabel}>
                    دلیل رد درخواست
                    <span> (در صورت رد الزامی است)</span>

                    <textarea
                      value={reason}
                      maxLength={2000}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="در صورت وجود نقص، دلیل رد درخواست را توضیح دهید..."
                    />
                  </label>

                  <div className={styles.decisionButtons}>
                    <button
                      type="button"
                      className={styles.rejectButton}
                      onClick={() => confirm("reject")}
                    >
                      <span>×</span>
                      رد درخواست
                    </button>

                    <button
                      type="button"
                      className={styles.approveButton}
                      onClick={() => confirm("approve")}
                    >
                      <span>✓</span>
                      تأیید درخواست
                    </button>
                  </div>
                </>
              ) : (
                <div className={styles.completedNotice}>
                  <Status status={data.verification_status} />

                  <p>
                    این درخواست قبلاً{" "}
                    {data.verification_status === "APPROVED"
                      ? "تأیید"
                      : "بررسی"}{" "}
                    شده است.
                  </p>

                  {data.rejection_reason && (
                    <p className={styles.rejectionReason}>
                      دلیل رد: {data.rejection_reason}
                    </p>
                  )}
                </div>
              )}

              {notice && (
                <p role="status" className={styles.notice}>
                  {notice}
                </p>
              )}
            </section>

            <dialog
              ref={modal}
              className={styles.modal}
              onCancel={(e) => {
                if (busy) e.preventDefault();
              }}
            >
              <button
                type="button"
                className={styles.close}
                disabled={busy}
                onClick={() => modal.current?.close()}
                aria-label="بستن"
              >
                ×
              </button>

              <div
                className={`${styles.decisionIcon} ${
                  action === "reject" ? styles.rejectIcon : ""
                }`}
              >
                {action === "approve" ? "✓" : "×"}
              </div>

              <h2>
                درخواست احراز هویت{" "}
                {action === "approve" ? "تأیید" : "رد"} شود؟
              </h2>

              <p>
                {action === "approve"
                  ? "با تأیید این درخواست، دسترسی مجری به امکانات مربوط به کاربران تأییدشده فعال می‌شود."
                  : "با رد این درخواست، احراز هویت مجری تأیید نخواهد شد."}
              </p>

              <div className={styles.modalPerson}>
                <b>{data.applicant.full_name}</b>
                <small dir="ltr">{id}</small>
              </div>

              {decisionError && (
                <p role="alert" className={styles.decisionError}>
                  {decisionError}
                </p>
              )}

              <div className={styles.modalActions}>
                <button
                  type="button"
                  disabled={busy}
                  className={
                    action === "reject"
                      ? styles.modalReject
                      : styles.approveButton
                  }
                  onClick={submit}
                >
                  {busy
                    ? "در حال ثبت..."
                    : action === "approve"
                      ? "✓ تأیید درخواست"
                      : "× ثبت رد درخواست"}
                </button>

                <button
                  type="button"
                  disabled={busy}
                  className={styles.cancelButton}
                  onClick={() => modal.current?.close()}
                >
                  انصراف
                </button>
              </div>
            </dialog>
          </>
        )}
      </div>
    </main>
  );
}