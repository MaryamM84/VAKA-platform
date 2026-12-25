"use client";

import { useEffect, useRef, useState } from "react";
import { apiRequest } from "@/lib/task-api";
import { normalizeDigits } from "@/lib/task-payload";

type Advice = {
  ai_available: boolean;
  needs_review: boolean;
  title_description_consistent: boolean | null;
  duration_is_reasonable: boolean | null;
  suggested_duration_minutes: number | null;
  message: string;
  reason: string | null;
};

export default function TaskConsistency({ title, description, duration, focus = "all", disabled, onEdit, onContinue }: {
  title: string; description: string; duration: string | number;
  focus?: "details" | "schedule" | "all"; disabled?: boolean;
  onEdit?: (step: number) => void; onContinue?: () => void;
}) {
  const [result, setResult] = useState<Advice>();
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  const minutes = Number(normalizeDigits(String(duration)));
  const valid = title.trim() && title.trim().length <= 180 && description.trim() && Number.isInteger(minutes) && minutes >= 1 && minutes <= 300;

  async function check() {
    if (!valid || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setFailed(false);
    try {
      const advice = await apiRequest<Advice>("/api/tasks/ai-consistency/", {
        method: "POST", signal: controller.signal,
        body: JSON.stringify({ title: title.trim(), description: description.trim(), estimated_duration_minutes: minutes }),
      });
      if (!controller.signal.aborted) setResult(advice);
    } catch {
      if (!controller.signal.aborted) { setFailed(true); setResult(undefined); }
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return <section className="vaka-card space-y-3 p-4 text-sm" aria-busy={loading}>
    <h3 className="font-bold text-[var(--vaka-primary)]">✧ بررسی هوشمند مأموریت</h3>
    <dl className="grid gap-2 sm:grid-cols-2">
      <div className="vaka-panel p-2"><dt>عنوان مأموریت</dt><dd className="font-semibold">{title || "—"}</dd></div>
      <div className="vaka-panel p-2"><dt>زمان تخمینی</dt><dd className="font-semibold">{minutes > 0 ? `${minutes.toLocaleString("fa-IR")} دقیقه` : "—"}</dd></div>
    </dl>
    <button type="button" className="vaka-secondary-button" disabled={!valid || loading || disabled} onClick={() => void check()}>
      {loading ? "در حال بررسی…" : focus === "details" ? "بررسی عنوان و توضیحات" : focus === "schedule" ? "بررسی زمان تخمینی" : "بررسی عنوان، توضیحات و زمان"}
    </button>
    {!valid && <p className="vaka-muted">برای بررسی، عنوان، توضیحات و زمان تخمینی ۱ تا ۳۰۰ دقیقه لازم است.</p>}
    {(failed || result?.ai_available === false) && <p role="status">بررسی هوشمند فعلاً در دسترس نیست. می‌توانید ثبت کار را ادامه دهید.</p>}
    {result?.ai_available && <div role="status" className="vaka-panel space-y-2 p-3">
      <strong>{result.needs_review ? "نیاز به بازبینی اطلاعات" : "نتیجه بررسی هوشمند"}</strong>
      <p>{result.message}</p>
      {result.reason && <p>{result.reason}</p>}
      {focus !== "schedule" && result.title_description_consistent !== null && <p>{result.title_description_consistent ? "عنوان و توضیحات سازگارند." : "عنوان و توضیحات را بازبینی کنید."}</p>}
      {focus !== "details" && result.duration_is_reasonable !== null && <p>{result.duration_is_reasonable ? "زمان تخمینی مناسب است." : "زمان تخمینی را بازبینی کنید."}</p>}
      {focus !== "details" && result.suggested_duration_minutes !== null && <p>زمان پیشنهادی {result.suggested_duration_minutes.toLocaleString("fa-IR")} دقیقه</p>}
      {result.needs_review && onEdit && <button type="button" className="vaka-secondary-button" disabled={disabled} onClick={() => onEdit(result.title_description_consistent === false ? 0 : 1)}>اصلاح اطلاعات</button>}
    </div>}
    {(result || failed) && onContinue && <button type="button" className="vaka-primary-button" disabled={disabled} onClick={onContinue}>ادامه ثبت کار</button>}
  </section>;
}
