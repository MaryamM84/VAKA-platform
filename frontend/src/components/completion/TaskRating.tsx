"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiRequestError } from "@/lib/task-api";
import { getEligibility, submitRating, type Eligibility } from "@/lib/ratings-api";
import s from "./TaskRating.module.css";

export default function TaskRating({ taskId, onRated }: { taskId: string; onRated?: () => void }) {
  const [data, setData] = useState<Eligibility>();
  const [attempt, setAttempt] = useState(0);
  const [score, setScore] = useState(0);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const locked = useRef(false);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    getEligibility(taskId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("وضعیت امتیازدهی دریافت نشد.");
      });
    return () => controller.abort();
  }, [taskId, attempt]);

  function reload() {
    setError("");
    setData(undefined);
    setAttempt((n) => n + 1);
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!data?.can_rate || !score || locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      const result = await submitRating(taskId, score, comment);
      setData({ ...data, can_rate: false, reason: "ALREADY_RATED", existing_rating: result });
      setSubmitted(true);
      onRated?.();
    } catch (e) {
      if (e instanceof ApiRequestError && e.status === 409) reload();
      else setError("ثبت امتیاز انجام نشد. دوباره تلاش کنید.");
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  if (!data)
    return (
      <div className={s.card} role="status">
        {error || "در حال بررسی امکان امتیازدهی…"}
        {error && (
          <button className="vaka-secondary-button" onClick={reload}>
            تلاش مجدد
          </button>
        )}
      </div>
    );
  const previous = data.existing_rating;
  const name = data.target_user?.full_name;
  if (previous && !submitted)
    return (
      <section id="task-rating" className={s.card} role="status">
        <strong>
          امتیاز شما به {name} ثبت شد · {previous.score.toLocaleString("fa-IR")} از ۵
        </strong>
        {previous.comment && <p dir="auto">{previous.comment}</p>}
      </section>
    );
  if (!data.target_user || (!data.can_rate && !submitted)) return null;
  return (
    <section id="task-rating">
    {submitted ? <p className={s.card} role="status">امتیاز شما به {name} ثبت شد.</p> :
      <button type="button" className="vaka-primary-button" onClick={() => dialog.current?.showModal()}>ثبت امتیاز و نظر</button>}
    <dialog ref={dialog} className={s.dialog} aria-labelledby="task-rating-title" onCancel={event => { if (busy) event.preventDefault(); }}>
    {submitted ? <div className={`${s.card} ${s.success}`}>
      <span className={s.successIcon} aria-hidden="true">✓</span>
      <h2 id="task-rating-title">نظر شما با موفقیت ثبت شد</h2>
      <p>امتیاز شما به {name} · {previous?.score.toLocaleString("fa-IR")} از ۵</p>
      <button type="button" className="vaka-primary-button" onClick={() => dialog.current?.close()}>متوجه شدم</button>
    </div> : <form className={s.card} onSubmit={send}>
      <header className={s.header}><h2 id="task-rating-title">ثبت امتیاز و نظر</h2><button type="button" aria-label="بستن" disabled={busy} onClick={() => dialog.current?.close()}>×</button></header>
      <fieldset disabled={busy}>
        <legend>تجربهٔ همکاری با {name} چطور بود؟</legend>
        <div className={s.stars}>
          {[1, 2, 3, 4, 5].map((value) => (
            <label key={value} data-active={value <= score}>
              <input
                type="radio"
                name="score"
                value={value}
                required
                checked={value === score}
                aria-label={value.toLocaleString("fa-IR") + " از ۵"}
                onChange={() => setScore(value)}
              />
              <span aria-hidden="true">★</span>
            </label>
          ))}
          {score > 0 && <strong>{score.toLocaleString("fa-IR")} از ۵</strong>}
        </div>
        <label>
          نظر شما (اختیاری)
          <textarea
            rows={2}
            maxLength={2000}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </label>
        <p>امتیاز و نظر شما عمومی است و پس از ثبت قابل ویرایش یا حذف نیست.</p>
        {error && <p role="alert">{error}</p>}
        <button type="submit" className="vaka-primary-button" disabled={!score || busy}>
          {busy ? "در حال ثبت…" : "ثبت نهایی امتیاز"}
        </button>
      </fieldset>
    </form>}
    </dialog>
    </section>
  );
}
