"use client";

import { useState } from "react";
import { WorkflowIcon, number } from "@/components/employer-workflow/shared";
import { Confirm } from "./CompletionParts";
import styles from "./Completion.module.css";

const imagePattern = /\.(avif|gif|jpe?g|png|webp)(?:[?#]|$)/i;
const isImage = (url: string) => imagePattern.test(url);

function evidenceLink(value: string): URL | null {
  try {
    if (!/^https:\/\//i.test(value)) return null;
    const url = new URL(value);
    if (url.username || url.password || url.href.length > 2048) return null;
    return url;
  } catch {
    return null;
  }
}

function documentName(url: string) {
  try {
    return decodeURIComponent(new URL(url).pathname.split("/").pop() || "مدرک تحویل");
  } catch {
    return "مدرک تحویل";
  }
}

export function CompletionDocuments({ links, onChange, compact = false }: {
  links: string[];
  onChange?: (links: string[]) => void;
  compact?: boolean;
}) {
  const [kind, setKind] = useState<"image" | "document" | null>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [replacing, setReplacing] = useState("");
  const safeLinks = links.filter(url => evidenceLink(url) !== null);
  const images = safeLinks.filter(isImage);
  const documents = safeLinks.filter(url => !isImage(url));
  const editing = !!onChange;

  function open(type: "image" | "document", url = "") {
    setKind(type);
    setValue(url);
    setReplacing(url);
    setError("");
  }

  function add() {
    if (!onChange) return;
    const url = evidenceLink(value.trim());
    if (!url) {
      setError("یک لینک HTTPS معتبر وارد کنید.");
      return;
    }
    if (kind === "image" && !isImage(url.href)) {
      setError("لینک مستقیم تصویر را با پسوند JPG، PNG یا WebP وارد کنید.");
      return;
    }
    if ((!replacing && links.length >= 10) || links.some(item => item === url.href && item !== replacing)) {
      setError("حداکثر ۱۰ لینک متفاوت قابل ثبت است.");
      return;
    }
    onChange(replacing ? links.map(item => item === replacing ? url.href : item) : [...links, url.href]);
    setKind(null);
  }

  const imageTiles = images.map((url, index) => <div className={styles.mediaTile} key={url}>
    <a href={url} target="_blank" rel="noopener noreferrer" aria-label={`مشاهده تصویر ${number(index + 1)}`}><WorkflowIcon name="image"/></a>
    {onChange && <button className={styles.removeTile} type="button" onClick={() => onChange(links.filter(item => item !== url))} aria-label={`حذف تصویر ${number(index + 1)}`}><WorkflowIcon name="close"/></button>}
  </div>);
  const documentRows = documents.map(url => <div key={url} className={styles.documentRow}>
    <span className={styles.documentIcon}><WorkflowIcon name="report"/></span>
    <div><bdi>{documentName(url)}</bdi><small>{editing ? "پیوست شد" : "مدرک تحویل"}</small></div>
    {onChange ? <button type="button" className="vaka-secondary-button" onClick={() => open("document", url)}>تغییر مدرک</button>
      : <a className="vaka-secondary-button" href={url} target="_blank" rel="noopener noreferrer">مشاهده فایل</a>}
  </div>);

  if (compact) return <div className={styles.compactDocuments}>
    {!!images.length && <div className={styles.compactImages}>{imageTiles}<span>{number(images.length)} تصویر نتیجه نهایی</span></div>}
    {documents.map(url => <a className={styles.documentChip} key={url} href={url} target="_blank" rel="noopener noreferrer"><WorkflowIcon name="report"/><bdi>{documentName(url)}</bdi></a>)}
  </div>;

  return <div className={styles.documents}>
    <div className={styles.labelRow}>
      <h3>تصاویر نتیجه نهایی کار{editing && " (امکان افزودن چند تصویر)"}</h3>
      {!!images.length && <small>{number(images.length)} تصویر پیوست شده</small>}
    </div>
    <div className={`${styles.mediaGrid} ${editing ? styles.mediaEdit : ""}`}>
      {imageTiles}
      {editing && <button type="button" className={`${styles.upload} ${styles.addImage}`} onClick={() => open("image")}>
        <WorkflowIcon name="image"/> افزودن تصاویر {images.length > 0 && "بیشتر"}
        <small>لینک مستقیم تصویر با فرمت JPG یا PNG</small>
      </button>}
    </div>
    {!editing && images.length === 0 && <p className={styles.muted}>تصویری ثبت نشده است.</p>}
    <h3>مدارک تحویل {editing && "نهایی"}</h3>
    {documentRows}
    {editing && <button type="button" className={`${styles.documentRow} ${styles.addDocument}`} onClick={() => open("document")}>
      <span className={styles.documentIcon}><WorkflowIcon name="clip"/></span>افزودن مدرک تحویل
    </button>}
    {!editing && documents.length === 0 && <p className={styles.muted}>مدرکی ثبت نشده است.</p>}
    {kind && <Confirm title={kind === "image" ? "افزودن تصویر" : "افزودن مدرک تحویل"} confirmLabel="افزودن" busy={false} onCancel={() => setKind(null)} onConfirm={add}>
      <span className={styles.form}><label>لینک HTTPS<input type="url" dir="ltr" value={value} onChange={event => setValue(event.target.value)} onKeyDown={event => { if (event.key === "Enter") add(); }} placeholder="https://"/></label></span>
      {error && <span role="alert" className={styles.errorText}>{error}</span>}
    </Confirm>}
  </div>;
}
