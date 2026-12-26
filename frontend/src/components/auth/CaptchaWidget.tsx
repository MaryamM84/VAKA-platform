"use client";

import { createPortal } from "react-dom";
import GoogleCaptcha from "./GoogleCaptcha";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchCaptcha,
  labels,
  verifyCaptcha,
  type CaptchaAction as Action,
  type CaptchaChallenge as Challenge,
  type CaptchaProof as Proof,
} from "@/lib/captcha-api";
import { CaptchaError } from "@/lib/request-errors";
import { toFa } from "@/components/ui/form-feedback";
import styles from "./CaptchaWidget.module.css";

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
  const [selection, setSelection] = useState<number[]>([]);
  const [help, setHelp] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);

  const [local, setLocal] = useState(false);
  const [token, setToken] = useState("");
  const google = puzzle?.provider === "google_recaptcha_v2";
  const ready = google ? !!token : !!selection.length;
  const changeToken = useCallback((value: string, message = "") => {
    setToken(value);
    setError(message);
  }, []);

  useEffect(() => {
    const modal = dialog.current!;
    // Google appends its challenge iframe to body. showModal would make it inert.
    if (google) modal.show();
    else modal.showModal();
    return () => modal.close();
  }, [google]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    fetchCaptcha(action, signal, local)
      .then((challenge) => {
        if (!signal.aborted) setPuzzle(challenge);
      })
      .catch((reason) => {
        if (!signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [action, revision, local]);

  const refresh = useCallback((message = "") => {
    setLoading(true);
    setError(message);
    setToken("");
    setSelection([]);
    setHelp(false);
    setPuzzle(null);
    setRevision((n) => n + 1);
  }, []);

  const useImageChallenge = useCallback(() => {
    setLocal(true);
    refresh();
  }, [refresh]);

  function toggle(index: number) {
    setError("");
    setSelection((cells) =>
      cells.includes(index)
        ? cells.filter((cell) => cell !== index)
        : [...cells, index],
    );
  }

  async function verify() {
    if (!puzzle || busy || !ready) return;
    setBusy(true);
    try {
      const result = await verifyCaptcha(puzzle, google ? token : selection);
      if (dialog.current?.open) finish(result);
    } catch (reason) {
      if (reason instanceof CaptchaError) refresh(reason.message);
      else
        setError(reason instanceof Error ? reason.message : "تأیید انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  const content = (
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
            !loading ? (
              "معمای جدید دریافت کنید."
            ) : (
              "در حال دریافت معما…"
            )
          ) : google ? (
            "گزینهٔ من ربات نیستم را انتخاب کنید."
          ) : (
            <>
              همهٔ خانه‌های حاوی
              <br />
              <strong>
                {labels[puzzle.kind]}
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
      {google && (
        <div className={styles.google}>
          <GoogleCaptcha
            siteKey={puzzle.site_key}
            onChange={changeToken}
            onUnavailable={puzzle.fallback_available ? useImageChallenge : undefined}
          />
          {puzzle.fallback_available && (
            <button
              type="button"
              className={styles.fallback}
              disabled={busy}
              onClick={useImageChallenge}
            >
              استفاده از کپچای تصویری واکا
            </button>
          )}
        </div>
      )}
      {puzzle && !google && (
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
      )}
      <div className={styles.line}>
        <span role="status" className={error ? styles.error : undefined}>
          {error || (puzzle && !google ? "هر خانه را فقط یک بار انتخاب کنید." : "")}
        </span>
        {puzzle && !google && (
          <span className={styles.count}>
            {toFa(String(selection.length))} انتخاب شده
          </span>
        )}
      </div>
      {help && (
        <p className={styles.helptext}>
          {google ? "پس از تکمیل کپچای گوگل، دکمهٔ تأیید را بزنید." : <>همهٔ خانه‌هایی را که نماد خواسته‌شده در آن‌ها دیده می‌شود انتخاب کنید.
          برای لغو انتخاب دوباره روی خانه بزنید.</>}
        </p>
      )}
      <div className={styles.tools}>
        <button
          type="button"
          className={styles.circle}
          disabled={busy || loading}
          onClick={() => refresh()}
          aria-label="معمای جدید"
        >
          <Icon path="M3 4v6h6M3.3 10a9 9 0 1 1 1.8 8" />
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
          disabled={!puzzle || busy || !ready}
        >
          {busy ? "در حال تأیید…" : "تأیید"}
          <Icon path="M5 12l5 5L20 7" />
        </button>
      </div>
    </dialog>
  );

  if (!google) return content;
  return createPortal(
    <div
      className={styles.googleLayer}
      onClick={(event) => {
        if (event.target === event.currentTarget) finish(null);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          finish(null);
        }
      }}
    >
      {content}
    </div>,
    document.body,
  );
}
