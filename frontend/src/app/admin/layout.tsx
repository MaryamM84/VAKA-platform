import AdminGuard from "@/components/admin/AdminGuard";
import styles from "./layout.module.css";

export const instant = false;

export default function Layout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AdminGuard>
      <div className={styles.adminLayout}>
        {children}
      </div>
    </AdminGuard>
  );
}