"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { TaskIcon } from "@/app/user/tasks/TaskVisuals";
import { getAccessToken } from "@/lib/auth-api";
import { ApiRequestError, apiRequest } from "@/lib/task-api";
import type { Task } from "@/components/TaskDetail/types";
import HomeIcon from "./HomeIcon";
import styles from "./RecommendedTasks.module.css";

type Recommendation = { task_id: string; title: string; score: number; distance_km: number | null; match_reasons: string[] };
type Result = { status: string; is_demo: boolean; recommendations: Recommendation[] };
type State = { phase: "hidden" | "loading" } | { phase: "ready"; result: Result } | { phase: "error"; message: string };
const format = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });
const reasonLabels = [
  { prefix: "تناسب دسته‌بندی یا مهارت", label: "مهارت مرتبط", tone: "skill" },
  { prefix: "زمان اجرای کار", label: "زمان مناسب", tone: "time" },
  { prefix: "شباهت معنایی", label: "علایق مشترک", tone: "interest" },
  { prefix: "امتیاز مثبت سوابق", label: "سابقهٔ مرتبط", tone: "history" },
] as const;

function matchBadges(item: Recommendation) {
  const distance = item.distance_km;
  const hasDistance = distance != null && Number.isFinite(distance) && distance >= 0;
  const badges = item.match_reasons.flatMap(reason => {
    if (hasDistance && reason.startsWith("فاصله تقریبی:")) return [];
    const match = reasonLabels.find(({ prefix }) => reason.startsWith(prefix));
    return [{ label: match?.label ?? reason, reason, tone: match?.tone ?? "history" }];
  });
  return hasDistance ? [...badges, {
    label: `${format.format(distance)} کیلومتر`, reason: "فاصلهٔ تقریبی", tone: "distance",
  }] : badges;
}

function RecommendationIcon({ icon, title }: { icon?: Task["icon"]; title: string }) {
  if (icon) return <HomeIcon name={icon} size={44} />;
  if (/مکالمه|گفت[‌و\s]*گو/.test(title)) return <TaskIcon name="chat" />;
  if (/excel|اکسل|جدول/i.test(title)) return <HomeIcon name="grid" size={44} />;
  if (/فهرست|صفحه[‌\s]*بندی/.test(title)) return <TaskIcon name="list" />;
  if (/جزوه|دست[‌\s]*نویس|تایپ/.test(title)) return <span className={styles.notebook} aria-hidden="true" />;
  return <span className={styles.clipboard} aria-hidden="true" />;
}

async function loadRecommendations(signal: AbortSignal) {
  const endpoint = "/api/discovery/recommendations/";
  try {
    return await apiRequest<Result>(endpoint, { signal });
  } catch (error) {
    // Synthetic mode requires a fixture ID, while live mode rejects one.
    if (signal.aborted || !(error instanceof ApiRequestError) || error.status !== 400) throw error;
    return apiRequest<Result>(`${endpoint}?demo_worker_id=W001`, { signal });
  }
}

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
      void loadRecommendations(request.signal).then(result => {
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
  const unavailable = result?.status === "disabled";
  const items = unavailable ? [] : result?.recommendations.slice(0, 5) ?? [];
  return <section className={styles.panel} dir="rtl" aria-label="مأموریت‌های پیشنهادی برای شما">
    <header className={styles.header}>
      <div>
        <h2>مأموریت‌های پیشنهادی برای شما</h2>
        <p>{result?.is_demo ? "پیشنهادهای نمونه برای نمایش عملکرد سامانه" : "بر اساس مهارت‌ها، موقعیت مکانی و زمان آزاد شما"}</p>
      </div>
      <span className={styles.headerArt} aria-hidden="true" />
    </header>
    {state.phase === "loading" && <p className={styles.status} role="status">در حال دریافت پیشنهادها…</p>}
    {state.phase === "error" && <div className={styles.status}><p role="status">{state.message}</p><button type="button" className="vaka-secondary-button" onClick={() => setAttempt(value => value + 1)}>تلاش مجدد</button></div>}
    {state.phase === "ready" && !items.length && <p className={styles.status} role="status">
      {unavailable ? "پیشنهادهای شخصی‌سازی‌شده فعلاً در دسترس نیستند." : "فعلاً مأموریت پیشنهادی در دسترس نیست. کارهای بازار را در ادامه ببینید."}
    </p>}
    {items.length > 0 && <div className={styles.cards}>{items.map(item => {
      const task = result?.is_demo ? undefined : tasks.find(candidate => String(candidate.id) === item.task_id);
      const score = Math.round(Math.min(1, Math.max(0, item.score)) * 100);
      const badges = matchBadges(item);
      return <article className={styles.card} key={item.task_id}>
        <span className={styles.taskIcon} aria-hidden="true">
          <RecommendationIcon icon={task?.icon} title={item.title} />
        </span>
        <div className={styles.details}>
          <h3>{item.title}</h3>
          {badges.length > 0 && <ul className={styles.badges} aria-label="دلایل پیشنهاد">
            {badges.map(({ label, reason, tone }, index) => <li key={index} data-tone={tone} title={reason}>
              <span className={styles.badgeIcon} aria-hidden="true" />
              {label}
            </li>)}
          </ul>}
          {!result?.is_demo && <div className={styles.actions}>
            {task && <span>{format.format(task.wageBudgetAmount)} {task.currencyCode === "IRR" ? "تومان" : task.currencyCode}</span>}
            <Link href={`/marketplace/tasks/${encodeURIComponent(item.task_id)}`}>مشاهده جزئیات مأموریت</Link>
          </div>}
        </div>
        <div className={styles.match}>
          <progress value={score} max={100} aria-label="امتیاز تطابق" />
          <div className={styles.score} aria-hidden="true"><strong>{format.format(score)}</strong><small>امتیاز تطابق</small></div>
        </div>
      </article>;
    })}</div>}
  </section>;
}
