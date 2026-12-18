import { NotificationProvider } from "@/components/notifications/NotificationProvider";
import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { AdminAccessProvider } from "@/components/admin/AdminAccess";
import SiteFooter from "@/components/layout/SiteFooter";
import SiteHeaderGate from "@/components/layout/SiteHeaderGate";

export const metadata: Metadata = {
  title: "واکا | VAKA",
  description: "پلتفرم واگذاری و انجام کارهای کوتاه‌مدت",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="fa" dir="rtl" data-scroll-behavior="smooth">
      <body className="font-vazirmatn antialiased">
        <AdminAccessProvider>
          <NotificationProvider>
            <Suspense fallback={null}>
              <SiteHeaderGate />
            </Suspense>
            {children}
            <Suspense fallback={null}>
              <SiteFooter />
            </Suspense>
          </NotificationProvider>
        </AdminAccessProvider>
      </body>
    </html>
  );
}
