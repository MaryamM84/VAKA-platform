import type { Metadata } from "next";
import LandingPage from "@/components/landing/LandingPage";

export const metadata: Metadata = {
  title: "واکا | از مهارت تا فرصت",
  description:
    "واکا؛ پلی میان مهارت‌ها و فرصت‌ها. فرصت شغلی مناسب خودت را پیدا کن یا نیروی حرفه‌ای موردنیازت را جذب کن.",
};

export default function Home() {
  return <LandingPage />;
}
