
"use client";

import { NotificationBell } from "@/components/notifications/NotificationCenter";

import { useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";

import { ADMIN_PATH } from "@/lib/admin-api";
import { useAdminAccess } from "./AdminAccess";
import styles from "./Admin.module.css";

export default function AdminHeader() {
  const { user } = useAdminAccess();
  const router = useRouter();
  const pathname = usePathname();

  const requestsMenuRef = useRef<HTMLDetailsElement>(null);

  const isDashboardActive = pathname === ADMIN_PATH;
  const isVerificationActive = pathname.startsWith(
    "/admin/worker-verifications"
  );
  const isDisputesActive = pathname.startsWith("/admin/disputes");

  function closeRequestsMenu() {
    if (requestsMenuRef.current) {
      requestsMenuRef.current.open = false;
    }
  }

  function logout() {
    localStorage.removeItem("vaka.auth");
    sessionStorage.removeItem("vaka.auth");
    window.dispatchEvent(new Event("vaka:auth-changed"));
    router.replace("/login");
  }

  return (
    <header className={styles.header}>
      <div className={styles.headerShell}>
        <Link href={ADMIN_PATH} className={styles.brand}>
          <Image
            src="/images/main logo.png"
            width={58}
            height={58}
            alt=""
          />

          <span>
            واکا
            <br />
            <b lang="en">VaKa</b>
          </span>

          <Image
            className={styles.illustration}
            src="/images/header-illustration.png"
            width={100}
            height={100}
            alt=""
          />
        </Link>

        <nav
          aria-label="منوی ادمین"
          className={styles.nav}
        >
          <Link
            className={isDashboardActive ? styles.active : ""}
            href={ADMIN_PATH}
          >
            داشبورد
          </Link>

          <details ref={requestsMenuRef}>
            <summary
              className={
                isVerificationActive || isDisputesActive
                  ? styles.active
                  : ""
              }
            >
              درخواست‌ها
            </summary>

            <div
              className={styles.dropdown}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "stretch",
                gap: "8px",
              }}
            >
              <Link
                href="/admin/worker-verifications"
                className={
                  isVerificationActive ? styles.active : ""
                }
                onClick={closeRequestsMenu}
              >
                احراز هویت
              </Link>

              <Link
                href="/admin/disputes"
                className={
                  isDisputesActive ? styles.active : ""
                }
                onClick={closeRequestsMenu}
              >
                شکایت‌ها و داوری
              </Link>
            </div>
          </details>

          <Link href="/admin/executors">
            لیست مجریان
          </Link>

          <Link href="/admin/categories">
            دسته‌بندی‌ها
          </Link>
        </nav>

        <div className={styles.headerActions}>
          <NotificationBell />
          <details>
            <summary aria-label="حساب کاربری">
              <span className={styles.initial}>
                {user?.full_name?.trim()[0] || "م"}
              </span>
            </summary>

            <div className={styles.dropdown}>
              <button onClick={logout}>
                خروج از حساب
              </button>
            </div>
          </details>
        </div>
      </div>
    </header>
  );
}
