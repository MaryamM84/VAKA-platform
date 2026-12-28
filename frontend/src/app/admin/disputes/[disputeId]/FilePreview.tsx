import styles from "../Disputes.module.css";

export function FilePreview({ url, name, type }: { url: string; name: string; type: string }) {
  const mime = type.split(";")[0].trim().toLowerCase();
  if (mime.startsWith("image/")) {
    return <div className={styles.filePreviewBody}><img src={url} alt={name} /></div>;
  }
  if (mime === "text/plain" || mime === "application/pdf") {
    return <iframe className={styles.filePreviewFrame} src={url} title={name}
      sandbox={mime === "text/plain" ? "" : undefined} />;
  }
  return <div className={styles.filePreviewUnsupported}>
    پیش‌نمایش این نوع فایل در مرورگر پشتیبانی نمی‌شود. از گزینه «دانلود فایل» استفاده کنید.
  </div>;
}
