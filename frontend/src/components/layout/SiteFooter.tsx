"use client";

import Image from "next/image";
import Link from "next/link";
import { useSelectedLayoutSegment } from "next/navigation";
import styles from "./SiteFooter.module.css";

const footerGroups: {
  heading: string;
  items: { label: string; href?: string }[];
}[] = [
  {
    heading: "دسترسی سریع",
    items: [
      { label: "دسته‌بندی‌ها", href: "/#categories" },
      { label: "فرصت‌های شغلی", href: "/marketplace" },
      { label: "چطور کار می‌کند؟", href: "/#how" },
      { label: "سوالات متداول", href: "/#faq" },
    ],
  },
  {
    heading: "همراهی با واکا",
    items: [
      { label: "عضویت در واکا", href: "/register" },
      { label: "پیشنهاد هوشمند", href: "/#match" },
      { label: "سوالات متداول", href: "/#faq" },
      { label: "همراهان و شرکا" },
    ],
  },
  {
    heading: "ارتباط با ما",
    items: [
      { label: "تماس با ما" },
      { label: "همکاری با واکا", href: "/#how" },
      { label: "قوانین و حریم خصوصی" },
    ],
  },
];

export default function SiteFooter() {
  const segment = useSelectedLayoutSegment();
  if (segment === null || segment === "(auth)") {
    return null;
  }

  return (
    <footer className={styles.footer} aria-label="پاورقی واکا">
      <div className={styles.scene}>
        <div className={styles.content}>
          <div className={styles.brand}>
            <div className={styles.mark}>
              <Image
                src="/images/site-footer/logo.png"
                width={89}
                height={88}
                alt=""
                unoptimized
              />
              <span className={styles.brandName}>واکا</span>
            </div>
            <p className={styles.tagline}><span>واکا؛ پلی میان مهارت‌ها و فرصت‌ها</span></p>
          </div>

          <nav className={styles.nav} aria-label="راهنمای واکا">
            {footerGroups.map(({ heading, items }) => (
              <section key={heading} className={styles.card}>
                <h2>{heading}</h2>
                <ul className={styles.links}>
                  {items.map(({ label, href }) => (
                    <li key={label}>
                      {href ? (
                        <Link href={href} prefetch={false}><span>{label}</span></Link>
                      ) : (
                        <span className={styles.unavailable}><span>{label}</span></span>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </nav>
        </div>
      </div>
      <div className={styles.reflection} aria-hidden="true" />
    </footer>
  );
}
