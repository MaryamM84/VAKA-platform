"use client";

import { useEffect, useRef, useState } from "react";
import { postJson } from "@/lib/auth-api";
import { CaptchaError } from "@/lib/request-errors";
import { toEn, toFa } from "@/components/ui/form-feedback";
import styles from "./CaptchaWidget.module.css";

type Action = "register" | "password" | "otp" | "resend" | "bid";
type Proof = { token: string; expires_in: number };
type Challenge = {
  challenge: string;
  kind: "light" | "bike" | "audio";
  media: string;
};
type Finish = (proof: Proof | null) => void;

// Keep the challenge out of the parent form and resolve cancellation without submitting.
export function useCaptcha() {
  const [action, setAction] = useState<Action | null>(null);
  const pending = useRef<Finish | null>(null);
  useEffect(
    () => () => {
      pending.current?.(null);
      pending.current = null;
    },
    [],
  );

  function request(action: Action) {
    return new Promise<Proof | null>((resolve) => {
      if (pending.current) return resolve(null);
      pending.current = resolve;
      setAction(action);
    });
  }

  // A rejected proof may be replaced by the user. Never replay a business
  // request after a network error, a rate limit, or any other failure.
  async function run<T>(
    action: Action,
    submit: (token: string) => Promise<T>,
  ): Promise<T | null> {
    const proof = await request(action);
    if (!proof) return null;
    try {
      return await submit(proof.token);
    } catch (reason) {
      if (!(reason instanceof CaptchaError)) throw reason;
      const replacement = await request(action);
      return replacement ? submit(replacement.token) : null;
    }
  }

  function finish(result: Proof | null) {
    pending.current?.(result);
    pending.current = null;
    setAction(null);
  }

  return {
    request,
    run,
    action,
    widget: action && <CaptchaWidget action={action} finish={finish} />,
  };
}

function Icon({ path }: { path: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}

export default function CaptchaWidget({
  action,
  finish,
}: {
  action: Action;
  finish: Finish;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [puzzle, setPuzzle] = useState<Challenge | null>(null);
  const [audio, setAudio] = useState(false);
  const [selection, setSelection] = useState<number[]>([]);
  const [digits, setDigits] = useState("");
  const [help, setHelp] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const answer = audio ? digits : selection.join(",");

  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => modal.close();
  }, []);

  useEffect(() => {
    let active = true;
    postJson<Challenge>("/api/auth/captcha/", { action, audio }).then(
      (challenge) => {
        if (active) setPuzzle(challenge);
      },
      (reason) => {
        if (active) setError(reason.message);
      },
    );
    return () => {
      active = false;
    };
  }, [action, audio, revision]);

  function refresh(useAudio: boolean, message = "") {
    setError(message);
    setAudio(useAudio);
    setSelection([]);
    setDigits("");
    setHelp(false);
    setPuzzle(null);
    setRevision((n) => n + 1);
  }

  function toggle(index: number) {
    setError("");
    setSelection((cells) =>
      cells.includes(index)
        ? cells.filter((cell) => cell !== index)
        : [...cells, index].sort((a, b) => a - b),
    );
  }

  async function verify() {
    if (!puzzle || busy || !answer) return;
    setBusy(true);
    try {
      const result = await postJson<Proof>("/api/auth/captcha/verify/", {
        challenge: puzzle.challenge,
        answer,
      });
      if (dialog.current?.open) finish(result);
    } catch (reason) {
      if (reason instanceof CaptchaError) refresh(audio, reason.message);
      else
        setError(reason instanceof Error ? reason.message : "تأیید انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      className={styles.modal}
      ref={dialog}
      dir="rtl"
      aria-labelledby="captcha-title"
      aria-describedby="captcha-lead"
      onCancel={(event) => {
        event.preventDefault();
        finish(null);
      }}
      onClick={(event) => {
        if (event.target !== event.currentTarget) return;
        const r = event.currentTarget.getBoundingClientRect();
        if (
          event.clientX < r.left ||
          event.clientX > r.right ||
          event.clientY < r.top ||
          event.clientY > r.bottom
        )
          finish(null);
      }}
    >
      <div className={styles.mast}>
        <h2 id="captcha-title">
          <Icon path="M12 2Q17 5 21 5V11Q21 18 12 22Q3 18 3 11V5Q7 5 12 2Z M8 12l3 3 5-6" />
          تأیید امنیتی واکا
        </h2>
        <p id="captcha-lead" className={styles.lead} aria-live="polite">
          {!puzzle ? (
            error ? (
              "معمای جدید دریافت کنید."
            ) : (
              "در حال دریافت معما…"
            )
          ) : audio ? (
            "تعداد زنگ‌های هر گروه را به ترتیب وارد کنید."
          ) : (
            <>
              همهٔ خانه‌های حاوی
              <br />
              <strong>
                {puzzle.kind === "light" ? "چراغ راهنمایی" : "دوچرخه"}
              </strong>{" "}
              را انتخاب کنید.
            </>
          )}
        </p>
        <button
          type="button"
          className={styles.exit}
          onClick={() => finish(null)}
          aria-label="بستن"
        >
          <Icon path="M6 6L18 18M6 18L18 6" />
        </button>
      </div>
      {puzzle &&
        (audio ? (
          <div className={styles.sound}>
            <audio controls src={puzzle.media} aria-label="پخش زنگ‌ها" />
            <label>
              چهار رقم به ترتیب شنیدن
              <input
                dir="ltr"
                inputMode="numeric"
                autoComplete="off"
                maxLength={4}
                value={digits}
                onChange={(e) =>
                  setDigits(toEn(e.target.value).replace(/\D/g, ""))
                }
                onKeyDown={(e) => {
                  if (e.key === "Enter" && digits.length === 4) void verify();
                }}
              />
            </label>
          </div>
        ) : (
          <div
            className={styles.puzzle}
            role="group"
            aria-label="جدول چهار در چهار"
            style={{ backgroundImage: `url("${puzzle.media}")` }}
          >
            {Array.from({ length: 16 }, (_, i) => (
              <button
                type="button"
                className={styles.tile}
                key={i}
                disabled={busy}
                aria-pressed={selection.includes(i)}
                aria-label={`ردیف ${toFa(String(1 + Math.floor(i / 4)))}، ستون ${toFa(String(4 - (i % 4)))} از راست`}
                onClick={() => toggle(i)}
              >
                <Icon path="M5 12l5 5L20 7" />
              </button>
            ))}
          </div>
        ))}
      <div className={styles.line}>
        <span role="status" className={error ? styles.error : undefined}>
          {error ||
            (audio
              ? "بین گروه‌ها مکث کوتاهی وجود دارد."
              : puzzle?.kind === "bike"
                ? "سایهٔ دوچرخه را حساب نکنید."
                : puzzle
                  ? "پایه و میلهٔ چراغ را حساب نکنید."
                  : "")}
        </span>
        {!audio && puzzle && (
          <span className={styles.count}>
            {toFa(String(selection.length))} انتخاب شده
          </span>
        )}
      </div>
      {help && (
        <p className={styles.helptext}>
          {audio
            ? "تعداد زنگ‌های هر گروه را بشمارید و چهار عدد را بدون فاصله بنویسید."
            : "تکه‌های تصویر جابه‌جا شده‌اند. هر خانه‌ای را که بخشی از جسم را نشان می‌دهد انتخاب کنید. برای لغو انتخاب دوباره روی خانه بزنید."}
        </p>
      )}
      <div className={styles.tools}>
        <button
          type="button"
          className={styles.circle}
          disabled={busy}
          onClick={() => refresh(audio)}
          aria-label="معمای جدید"
        >
          <Icon path="M3 4v6h6M3.3 10a9 9 0 1 1 1.8 8" />
        </button>
        <button
          type="button"
          className={styles.circle}
          disabled={busy}
          aria-pressed={audio}
          onClick={() => refresh(!audio)}
          aria-label={audio ? "معمای تصویری" : "معمای صوتی"}
        >
          <Icon path="M3 16v-4a9 9 0 0 1 18 0v4M3 14h4v7H5a2 2 0 0 1-2-2zM21 14h-4v7h2a2 2 0 0 0 2-2z" />
        </button>
        <button
          type="button"
          className={styles.circle}
          aria-label="راهنما"
          aria-expanded={help}
          onClick={() => setHelp(!help)}
        >
          <Icon path="M12 16v-5M12 7.5h.01M2.75 12a9.25 9.25 0 1 0 18.5 0a9.25 9.25 0 1 0-18.5 0" />
        </button>
        <button
          type="button"
          className={styles.verify}
          onClick={verify}
          disabled={
            !puzzle || busy || (audio ? digits.length !== 4 : !selection.length)
          }
        >
          {busy ? "در حال تأیید…" : "تأیید"}
          <Icon path="M5 12l5 5L20 7" />
        </button>
      </div>
    </dialog>
  );
}
