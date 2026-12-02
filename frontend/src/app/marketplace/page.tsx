import type { Metadata } from "next";
import HomePage from "@/components/home/HomePage";

export const metadata: Metadata = {
  title: "واکا | بازار کارها",
};

export default function Marketplace() {
  return <HomePage />;
}
