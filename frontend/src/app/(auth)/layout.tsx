import type { ReactNode } from "react";
import AuthScreen from "@/components/auth/AuthScreen";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return <AuthScreen>{children}</AuthScreen>;
}