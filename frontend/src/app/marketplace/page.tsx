import type { Metadata } from "next";
import { Suspense } from "react";
import HomePage from "@/components/home/HomePage";

export const metadata: Metadata = {
  title: "واکا | بازار کارها",
};

export default function Marketplace() {
  return (
    <Suspense fallback={null}>
      <HomePage />
    </Suspense>
  );
}
