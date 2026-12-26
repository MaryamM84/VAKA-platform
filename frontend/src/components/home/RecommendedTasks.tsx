"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getAccessToken } from "@/lib/auth-api";
import { ApiRequestError, apiRequest } from "@/lib/task-api";
import type { Task } from "@/components/TaskDetail/types";

type Recommendation = { task_id: string; title: string; score: number; distance_km: number | null; match_reasons: string[] };
type Result = { status: string; is_demo: boolean; recommendations: Recommendation[] };
type State = { phase: "hidden" | "loading" } | { phase: "ready"; result: Result } | { phase: "error"; message: string };
const format = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });

function failureMessage(error: unknown) {
  if (error instanceof ApiRequestError) {
    if (error.status === 429) return error.message;
    if (error.status === 404) return "سرویس پیشنهاد مأموریت روی سرور در دسترس نیست.";
    if (error.status === 400) return "سرور درخواست پیشنهاد مأموریت را نپذیرفت. تنظیمات سرویس باید بررسی شود.";
  }
  return "دریافت پیشنهادها انجام نشد. دوباره تلاش کنید.";
}

export default function RecommendedTasks({ tasks }: { tasks: Task[] }) {
  const [state, setState] = useState<State>({ phase: "hidden" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!getAccessToken()) return;
    const request = new AbortController();
    const frame = requestAnimationFrame(() => {
      setState({ phase: "loading" });
      void apiRequest<Result>("/api/discovery/recommendations/", { signal: request.signal }).then(result => {
        if (request.signal.aborted) return;
        if (!Array.isArray(result?.recommendations)) {
          setState({ phase: "error", message: "پاسخ سرویس پیشنهاد مأموریت معتبر نیست." });
          return;
        }
        setState({ phase: "ready", result });
      }).catch(error => {
        if (request.signal.aborted) return;
        setState(error instanceof ApiRequestError && [401, 403].includes(error.status)
          ? { phase: "hidden" }
          : { phase: "error", message: failureMessage(error) });
      });
    });
    return () => { request.abort(); cancelAnimationFrame(frame); };
  }, [attempt]);

  if (state.phase === "hidden") return null;
  const result = state.phase === "ready" ? state.result : undefined;
  const unavailable = result?.status === "disabled" || result?.is_demo;
  const items = unavailable ? [] : result?.recommendations.slice(0, 5) ?? [];
  return <section className="vaka-card mb-4 space-y-3 p-4" aria-label="مأموریت‌های پیشنهادی برای شما">
    <h2 className="font-bold text-[var(--vaka-primary)]">✧ مأموریت‌های پیشنهادی برای شما</h2>
    <p className="vaka-muted text-sm">بر اساس مهارت‌ها، موقعیت مکانی و زمان آزاد شما</p>
    {state.phase === "loading" && <p role="status">در حال دریافت پیشنهادها…</p>}
    {state.phase === "error" && <p role="status">{state.message} <button type="button" className="vaka-secondary-button" onClick={() => setAttempt(value => value + 1)}>تلاش مجدد</button></p>}
    {state.phase === "ready" && !items.length && <p role="status">
      {unavailable ? "پیشنهادهای شخصی‌سازی‌شده فعلاً در دسترس نیستند." : "فعلاً مأموریت پیشنهادی در دسترس نیست. کارهای بازار را در ادامه ببینید."}
    </p>}
    {items.map(item => {
      const task = tasks.find(candidate => String(candidate.id) === item.task_id);
      const score = Math.round(Math.min(1, Math.max(0, item.score)) * 100);
      return <article className="vaka-panel space-y-2 p-3" key={item.task_id}>
        <div className="flex items-start justify-between gap-3">
          <div><h3 className="font-bold">{item.title}</h3>{task && <p className="vaka-muted text-sm">{format.format(task.wageBudgetAmount)} {task.currencyCode === "IRR" ? "تومان" : task.currencyCode}</p>}</div>
          <div className="text-center"><strong className="text-[var(--vaka-primary)]">{format.format(score)}</strong><small className="block">امتیاز تطابق</small></div>
        </div>
        <progress className="block w-full accent-[var(--vaka-primary)]" value={score} max={100} aria-label="امتیاز تطابق"/>
        <ul className="flex flex-wrap gap-2 text-xs">
          {item.match_reasons.map((reason, index) => <li key={index}>{reason}</li>)}
          {item.distance_km != null && item.distance_km >= 0 && <li>فاصله {format.format(item.distance_km)} کیلومتر</li>}
        </ul>
        <Link className="text-sm font-bold text-[var(--vaka-primary)]" href={`/marketplace/tasks/${encodeURIComponent(item.task_id)}`}>مشاهده جزئیات مأموریت</Link>
      </article>;
    })}
  </section>;
}
