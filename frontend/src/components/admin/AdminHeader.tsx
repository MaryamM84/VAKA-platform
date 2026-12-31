"use client";

import { NotificationBell } from "@/components/notifications/NotificationCenter";
import Image from "next/image";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import { useAdminAccess } from "./AdminAccess";
import styles from "./Admin.module.css";

const adminLinks = [
  { href: "/admin/categories", label: "دسته‌بندی‌ها", match: "/admin/categories" },
  { href: "/admin/executors", label: "لیست مجریان", match: "/admin/executors" },
  { href: "/admin/worker-verifications", label: "احراز هویت", match: "/admin/worker-verifications" },
  { href: "/admin/disputes", label: "شکایت‌ها و داوری", match: "/admin/disputes" },
];

export default function AdminHeader() {
  const { user } = useAdminAccess();
  const router = useRouter();
  const pathname = usePathname();

  function logout() {
    localStorage.removeItem("vaka.auth");
    sessionStorage.removeItem("vaka.auth");
    window.dispatchEvent(new Event("vaka:auth-changed"));
    router.replace("/login");
  }

  return (
    <header className={styles.adminGlassHeader}>
      <div className={styles.adminHeaderShell}>
        <Link href="/admin" className={styles.adminBrand} aria-label="واکا، پنل مدیریت">
          <Image src="/images/main logo.png" width={48} height={48} alt="" priority />
          <span className={styles.adminBrandWords}>
            <strong>واکا</strong>
            <b lang="en">VaKa</b>
          </span>
          <Image
            src="/images/header-mascot.webp"
            width={176}
            height={140}
            alt=""
            priority
            className={styles.adminHeaderMascot}
          />
        </Link>

        <nav className={styles.adminMainNav} aria-label="بخش‌های پنل مدیریت">
          {adminLinks.map((item) => {
            const active = pathname === item.match || pathname.startsWith(`${item.match}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={active ? styles.adminNavActive : undefined}
                aria-current={active ? "page" : undefined}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className={styles.adminHeaderActions}>
          <NotificationBell />
          <details className={styles.adminProfileMenu}>
            <summary aria-label="حساب کاربری">
              <span className={styles.adminInitial}>
                {user?.full_name?.trim()[0] || "م"}
              </span>
            </summary>
            <div className={styles.adminProfileDropdown}>
              <span className={styles.adminProfileName}>{user?.full_name || "مدیر پنل"}</span>
              <button type="button" onClick={logout}>خروج از حساب</button>
            </div>
          </details>
        </div>
      </div>
    </header>
  );
}
