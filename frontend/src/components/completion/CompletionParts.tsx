"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Card, WorkflowIcon, money } from "@/components/employer-workflow/shared";
import type { CompletionFinance, EvidenceFile } from "@/lib/completion-api";
import styles from "./Completion.module.css";

type Icon = Parameters<typeof WorkflowIcon>[0]["name"];
export const errorMessage = (error: unknown) => error instanceof Error ? error.message : "عملیات انجام نشد.";

export function Section({ title, icon = "report", className = "", children }: { title: string; icon?: Icon; className?: string; children: ReactNode }) {
  return <Card className={`${styles.card} ${className}`}><h2 className={styles.title}><WorkflowIcon name={icon}/>{title}</h2>{children}</Card>;
}

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return <dl className={styles.facts}>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? "—"}</dd></div>)}</dl>;
}

export function StageHeading({ title, description, badge }: { title: string; description: string; badge?: string }) {
  return <header className={styles.stageHeading}>
    <div><h2>{title}</h2><p>{description}</p></div>
    {badge && <span className={styles.status}>{badge}</span>}
  </header>;
}

export function Finance({ finance, employer }: { finance: CompletionFinance; employer: boolean }) {
  const amount = (value: number | null) => value === null ? "—" : money(value, finance.currency_code);
  const settled = finance.task_status === "COMPLETED";
  return <Section title={settled ? "خلاصه تسویه نهایی" : "خلاصه تسویه در صندوق امن"} icon={employer ? "shield" : "wallet"} className={styles.finance}>
    <p>{settled ? "دستمزد خالص پرداخت‌شده" : employer ? "مانده صندوق امن پیش از تأیید شما" : "مانده قابل دریافت پس از تأیید کارفرما"}</p>
    <strong className={styles.financeAmount} dir="rtl">{amount(settled || !employer ? finance.worker_net_wage : finance.held)}</strong>
    <dl>{([
      ["کل مبلغ توافق‌شده در صندوق امن", finance.held === null || settled ? null : finance.held + finance.reimbursed],
      ["قبلاً آزادشده و پرداخت‌شده", finance.reimbursed],
      [settled ? "بازگشت به کارفرما" : "باقی‌مانده جهت تسویه نهایی", settled ? finance.employer_refund : finance.held],
    ] as const).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{amount(value)}</dd></div>)}</dl>
    <details className={styles.financeDetails}>
      <summary>جزئیات بودجه و دستمزد</summary>
      <dl>
        <div><dt>دستمزد توافق‌شده</dt><dd>{amount(finance.agreed_wage)}</dd></div>
        <div><dt>بودجه اولیه خرید</dt><dd>{amount(finance.purchase_budget)}</dd></div>
        <div><dt>هزینه در انتظار بررسی</dt><dd>{amount(finance.pending)}</dd></div>
        <div><dt>بودجه استفاده‌نشده خرید</dt><dd>{amount(finance.unused_purchase_budget)}</dd></div>
      </dl>
    </details>
  </Section>;
}

export function Confirm({ title, children, busy, onCancel, onConfirm, confirmLabel = "تأیید نهایی" }: { title: string; children: ReactNode; busy: boolean; onCancel: () => void; onConfirm: () => void; confirmLabel?: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className={styles.dialog} aria-labelledby="completion-confirm-title" onCancel={event => {event.preventDefault(); if (!busy) onCancel();}}>
    <h2 id="completion-confirm-title">{title}</h2>
    <div className={styles.dialogBody}>{children}</div>
    <div className={styles.actions}>
      <button type="button" className="vaka-primary-button" disabled={busy} onClick={onConfirm}>{busy ? "در حال ارسال…" : confirmLabel}</button>
      <button type="button" className="vaka-secondary-button" disabled={busy} onClick={onCancel}>انصراف</button>
    </div>
  </dialog>;
}

function LocalFile({ file, onRemove, disabled }: { file: File; onRemove: () => void; disabled: boolean }) {
  const image = useRef<HTMLImageElement>(null);
  const link = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    const preview = URL.createObjectURL(file);
    if (image.current) image.current.src = preview;
    if (link.current) link.current.href = preview;
    return () => URL.revokeObjectURL(preview);
  }, [file]);
  return <div className={styles.file}>
    {/* Local object URLs are created from the selected file. */}
    {/* eslint-disable-next-line @next/next/no-img-element */}
    {file.type.startsWith("image/") ? <img ref={image} alt={file.name}/> : <span className={styles.fileThumb}><WorkflowIcon name="report"/></span>}
    <a ref={link} target="_blank" rel="noopener noreferrer">{file.name}</a>
    <button type="button" className={styles.removeTile} disabled={disabled} onClick={onRemove} aria-label={`حذف ${file.name}`}><WorkflowIcon name="close"/></button>
  </div>;
}

export function Upload({ label, files, onChange, disabled }: { label: string; files: File[]; onChange: (files: File[]) => void; disabled: boolean }) {
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  function addFiles(selected: File[]) {
    if (files.length + selected.length > 5 || selected.some(file => !["image/jpeg", "image/png", "image/webp", "application/pdf"].includes(file.type) || !file.size || file.size > 10 * 1024 * 1024)) {
      setError("نوع، حجم یا تعداد فایل‌ها معتبر نیست.");
      return;
    }
    setError("");
    onChange([...files, ...selected]);
  }
  return <>
    <label className={`${styles.upload} ${styles.disputeDrop}`} onDragOver={event => event.preventDefault()} onDrop={event => {
      event.preventDefault();
      if (!disabled) addFiles(Array.from(event.dataTransfer.files));
    }}>
      <span className={styles.uploadIcon}><WorkflowIcon name="upload"/></span>{label}
      <small>یا فایل‌ها را بکشید و رها کنید (حداکثر ۵ فایل PDF، JPEG، PNG یا WebP، هر فایل تا ۱۰ مگابایت)</small>
      <input ref={input} className="sr-only" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" multiple disabled={disabled} onChange={event => {
        addFiles(Array.from(event.currentTarget.files ?? []));
        event.currentTarget.value = "";
      }}/>
    </label>
    {error && <p className={styles.danger} role="alert">{error}</p>}
    {files.length > 0 && <div className={styles.uploadFiles}>{files.map((file, index) => <LocalFile key={`${file.name}-${file.lastModified}-${index}`} file={file} disabled={disabled} onRemove={() => {
      setError("");
      onChange(files.filter((_, position) => position !== index));
    }}/>)}{files.length < 5 && <button className={styles.addFile} type="button" disabled={disabled} onClick={() => input.current?.click()}><b>+</b>افزودن فایل</button>}</div>}
  </>;
}

type FetchAttachment = (id: string, signal: AbortSignal) => Promise<Blob>;

function PrivateFile({ file, download }: { file: EvidenceFile; download: FetchAttachment }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [requested, setRequested] = useState(false);
  const image = file.mime_type.startsWith("image/");
  useEffect(() => {
    if (!image && !requested) return;
    const controller = new AbortController();
    let preview = "";
    void download(file.evidence_id, controller.signal).then(blob => {
      if (controller.signal.aborted) return;
      if (blob.type !== file.mime_type) throw new Error("نوع فایل معتبر نیست.");
      preview = URL.createObjectURL(blob);
      setUrl(preview);
    }).catch(error => {
      if (!controller.signal.aborted) setError(errorMessage(error));
    });
    return () => {
      controller.abort();
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [download, file.evidence_id, file.mime_type, image, requested]);
  return <div className={styles.file}>
    {/* Authenticated file responses are exposed to the browser as object URLs. */}
    {/* eslint-disable-next-line @next/next/no-img-element */}
    {image && url ? <img src={url} alt={file.file_name}/> : <span className={styles.fileThumb}><WorkflowIcon name="report"/></span>}
    {url ? <a href={url} target="_blank" rel="noopener noreferrer">{file.file_name}</a> : <span>{file.file_name}</span>}
    {!url && !image && !requested && <button type="button" className="vaka-secondary-button" onClick={() => setRequested(true)}>دریافت مدرک</button>}
    {error && <small role="alert">{error}</small>}
  </div>;
}

export function Evidence({ files, download }: { files: EvidenceFile[]; download: FetchAttachment }) {
  if (!files.length) return <p className={styles.muted}>مدرکی ثبت نشده است.</p>;
  return <div className={styles.files}>{files.map(file => <PrivateFile key={file.evidence_id} file={file} download={download}/>)}</div>;
}
