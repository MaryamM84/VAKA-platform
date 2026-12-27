"use client";

import { useEffect, useState } from "react";
import { getPublicWorkerProfile } from "@/lib/profile-api";
import { getReviews, type Review } from "@/lib/ratings-api";

const format = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 2 });
const workers = new Map<string, ReturnType<typeof getPublicWorkerProfile>>();

export function RatingSummary({ average, count }: { average?: number | string | null; count?: number | string | null }) {
  if (average == null || !Number.isFinite(Number(average)) || Number(average) <= 0 || (count != null && Number(count) === 0)) {
    return <span className="vaka-muted text-xs">هنوز امتیازی ثبت نشده است.</span>;
  }
  return <span className="text-sm"><strong className="text-[#8b571f]"><span aria-hidden="true">★ </span>{format.format(Number(average))} از ۵</strong>{count != null && <span className="vaka-muted"> ({format.format(Number(count))} نظر)</span>}</span>;
}

export function WorkerRating({ profileId, average, count }: { profileId: string; average?: number | string | null; count?: number | string | null }) {
  const [remote, setRemote] = useState<{ id: string; average: number | string | null; count: number | string }>();
  const [failed, setFailed] = useState("");
  useEffect(() => {
    if (!profileId || (count !== undefined && average !== undefined)) return;
    let active = true;
    let request = workers.get(profileId);
    if (!request) {
      request = getPublicWorkerProfile(profileId).finally(() => workers.delete(profileId));
      workers.set(profileId, request);
    }
    void request.then(profile => {
      if (active) setRemote({ id: profileId, average: profile.average_rating, count: profile.rating_count });
    }).catch(() => { if (active) setFailed(profileId); });
    return () => { active = false; };
  }, [profileId, average, count]);
  if (average !== undefined && count !== undefined) return <RatingSummary average={average} count={count}/>;
  if (remote?.id === profileId) return <RatingSummary average={remote.average} count={remote.count}/>;
  if (failed === profileId) return <span className="vaka-muted text-xs">امتیاز در دسترس نیست.</span>;
  return null;
}

export function EmployerRating({ userId, average, count }: { userId?: string; average?: number | null; count?: number | null }) {
  const [data, setData] = useState<{ id: string; average: number; count: number }>();
  const hasMetrics = average !== undefined && count !== undefined;
  useEffect(() => {
    if (!userId || hasMetrics) return;
    const request = new AbortController();
    void getReviews(userId, 1, request.signal).then(result => {
      if (!request.signal.aborted) setData({ id: userId, average: result.average_rating, count: result.rating_count });
    }).catch(() => undefined);
    return () => request.abort();
  }, [hasMetrics, userId]);
  if (hasMetrics) return <RatingSummary average={average} count={count}/>;
  if (!data || data.id !== userId) return null;
  return <RatingSummary average={data.average} count={data.count}/>;
}

export function ReviewList({ userId }: { userId: string }) {
  const [data, setData] = useState<{ items: Review[]; next: boolean }>({ items: [], next: false });
  const [page, setPage] = useState(1);
  const [completedPage, setCompletedPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const [failure, setFailure] = useState<{ page: number; attempt: number }>();
  useEffect(() => {
    const request = new AbortController();
    void getReviews(userId, page, request.signal).then(result => {
      if (request.signal.aborted) return;
      setData(previous => ({ items: page === 1 ? result.results : [...previous.items, ...result.results], next: !!result.next }));
      setCompletedPage(page);
    }).catch(() => { if (!request.signal.aborted) setFailure({ page, attempt: retry }); });
    return () => request.abort();
  }, [userId, page, retry]);
  const failed = failure?.page === page && failure.attempt === retry && completedPage !== page;
  return <section className="vaka-card space-y-3 p-5">
    <h3 className="font-bold">نظرات کاربران</h3>
    {!data.items.length && completedPage === 1 && <p className="vaka-muted">هنوز نظری ثبت نشده است.</p>}
    <div className="grid gap-3 md:grid-cols-3">{data.items.map(review => <article key={review.rating_id} className="vaka-panel space-y-2 p-3">
      <header className="flex flex-wrap justify-between gap-2"><strong>{review.reviewer.full_name || (review.reviewer_role === "EMPLOYER" ? "کارفرما" : "مجری")}</strong><RatingSummary average={review.score}/></header>
      {review.comment && <p className="break-words text-sm" dir="auto">{review.comment}</p>}
      <small className="vaka-muted">{review.task_title}</small>
    </article>)}</div>
    {failed ? <button type="button" className="vaka-secondary-button" onClick={() => setRetry(value => value + 1)}>تلاش مجدد برای دریافت نظرات</button>
      : completedPage < page ? <p role="status">در حال دریافت نظرات…</p>
        : data.next && <button type="button" className="vaka-secondary-button" onClick={() => setPage(value => value + 1)}>نظرات بیشتر</button>}
  </section>;
}
