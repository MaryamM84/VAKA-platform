import Image from "next/image";
import Link from "next/link";
import styles from "./NotFound.module.css";

export default function NotFound() {
  return (
    <main className={styles.page} dir="rtl">
      <section className={styles.card} aria-labelledby="not-found-title">
        <div className={styles.content}>
          <span className={styles.eyebrow}>
            <span aria-hidden="true" /> خطای ۴۰۴
          </span>
          <h1 id="not-found-title">انگار مسیر رو گم کردیم!</h1>
          <p className={styles.description}>
            صفحه‌ای که دنبالش هستید پیدا نشد. ممکن است آدرس تغییر کرده باشد
            یا صفحه دیگر در دسترس نباشد.
          </p>
          <p className={styles.reassurance}>
            نگران نباشید؛ مسیر اصلی واکا همین نزدیکی است.
          </p>
          <Link href="/" className={`vaka-primary-button ${styles.homeLink}`}>
            بازگشت به صفحه اصلی
            <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M19 12H5m7-7-7 7 7 7" />
            </svg>
          </Link>
        </div>

        <div className={styles.illustration} aria-hidden="true">
          <div className={styles.halo} />
          <svg className={styles.route} viewBox="0 0 420 340" fill="none" preserveAspectRatio="xMidYMid meet">
            <path d="M48 275C12 207 83 167 145 185S225 253 307 222 386 140 355 91" stroke="currentColor" strokeWidth="2" strokeDasharray="5 8" strokeLinecap="round" />
            <circle cx="48" cy="275" r="5" fill="currentColor" />
          </svg>
          <span className={styles.code} dir="ltr">404</span>
          <span className={styles.question}>؟</span>
          <span className={styles.pin}>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20 10c0 5-8 10-8 10S4 15 4 10a8 8 0 1 1 16 0Z" />
              <circle cx="12" cy="10" r="2.5" />
            </svg>
          </span>
          <Image
            className={styles.character}
            src="/images/Multitasking Parcel Delivery Character.png"
            alt=""
            width={1024}
            height={1536}
            sizes="(max-width: 640px) 150px, 235px"
          />
        </div>
      </section>
    </main>
  );
}
