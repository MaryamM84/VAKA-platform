"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiRequestError } from "@/lib/task-api";
import { getEligibility, submitRating, type Eligibility } from "@/lib/ratings-api";
import s from "./TaskRating.module.css";

export default function TaskRating({ taskId }: { taskId: string }) {
  const [data, setData] = useState<Eligibility>();
  const [attempt, setAttempt] = useState(0);
  const [score, setScore] = useState(0);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);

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
  if (previous)
    return (
      <section className={s.card} role="status">
        <strong>
          امتیاز شما به {name} ثبت شد · {previous.score.toLocaleString("fa-IR")} از ۵
        </strong>
        {previous.comment && <p dir="auto">{previous.comment}</p>}
      </section>
    );
  if (!data.can_rate || !data.target_user) return null;
  return (
    <form className={s.card} onSubmit={send}>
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
    </form>
  );
}
