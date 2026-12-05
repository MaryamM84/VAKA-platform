"use client";

import { AuthIcon } from "./AuthIcon";
import { AuthHeading, AuthSubmit } from "./AuthScreen";
import styles from "./AuthScreen.module.css";
import { useEffect, useId, useRef, useState } from "react";
import { FieldError, toEn, toFa } from "@/components/ui/form-feedback";

type OtpVerificationProps = {
  /** شماره موبایلی که کد برایش ارسال شده است. */
  phone: string;
  /** تعداد ارقام کد مطابق مستندات API (۵ رقم). */
  length?: number;
  /** مدت انتظار ارسال مجدد به ثانیه. */
  resendSeconds?: number;
  loading?: boolean;
  resendLoading?: boolean;
  error?: string;
  onVerify: (code: string) => void | Promise<void>;
  /** با false اعلام می‌کند ارسال مجدد موفق نبوده و شمارنده نباید ریست شود. */
  onResend: () => boolean | void | Promise<boolean | void>;
  onBack: () => void;
};

const formatTime = (total: number) => {
  const minutes = String(Math.floor(total / 60)).padStart(2, "0");
  const seconds = String(total % 60).padStart(2, "0");
  return toFa(`${minutes}:${seconds}`);
};

export default function OtpVerification({
  phone,
  length = 5,
  resendSeconds = 59,
  loading = false,
  resendLoading = false,
  error,
  onVerify,
  onResend,
  onBack,
}: OtpVerificationProps) {
  const [values, setValues] = useState<string[]>(() => Array(length).fill(""));
  const [secondsLeft, setSecondsLeft] = useState(resendSeconds);
  const errorId = useId();
  const inputsRef = useRef<(HTMLInputElement | null)[]>([]);

  const code = values.join("");
  const isComplete = code.length === length;
  const isBusy = loading || resendLoading;

  useEffect(() => {
    inputsRef.current[0]?.focus();
  }, []);

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const timer = window.setTimeout(() => {
      setSecondsLeft((current) => Math.max(0, current - 1));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [secondsLeft]);

  function focusInput(index: number) {
    inputsRef.current[index]?.focus();
    inputsRef.current[index]?.select();
  }

  function fillFrom(start: number, digits: string) {
    const availableDigits = digits.slice(0, length - start).split("");
    const next = [...values];
    availableDigits.forEach((digit, offset) => {
      next[start + offset] = digit;
    });
    setValues(next);
    focusInput(Math.min(start + availableDigits.length, length - 1));
  }

  function handleChange(index: number, raw: string) {
    const digits = toEn(raw).replace(/\D/g, "");

    if (!digits) {
      const next = [...values];
      next[index] = "";
      setValues(next);
      return;
    }

    fillFrom(index, digits);
  }

  function handleKeyDown(
    index: number,
    event: React.KeyboardEvent<HTMLInputElement>
  ) {
    if (event.key === "Backspace" && !values[index] && index > 0) {
      event.preventDefault();
      const next = [...values];
      next[index - 1] = "";
      setValues(next);
      focusInput(index - 1);
      return;
    }

    if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      focusInput(index - 1);
    } else if (event.key === "ArrowRight" && index < length - 1) {
      event.preventDefault();
      focusInput(index + 1);
    }
  }

  function handlePaste(
    index: number,
    event: React.ClipboardEvent<HTMLInputElement>
  ) {
    event.preventDefault();
    const digits = toEn(event.clipboardData.getData("text")).replace(/\D/g, "");
    if (digits) fillFrom(index, digits);
  }

  async function handleResend() {
    if (secondsLeft > 0 || isBusy) return;
    const result = await onResend();
    if (result === false) return;

    setValues(Array(length).fill(""));
    setSecondsLeft(resendSeconds);
    focusInput(0);
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isComplete || isBusy) return;
    await onVerify(code);
  }

  return (
    <>
      <AuthHeading title="کد تأیید را وارد کنید">
        کد {toFa(String(length))} رقمی ارسال‌شده به شماره{" "}
        <bdi dir="ltr" className={styles.phoneCode}>{toFa(phone)}</bdi>{" "}
        را وارد نمایید.{" "}
        <button type="button" className={styles.link} onClick={onBack} disabled={isBusy}>
          ویرایش شماره
        </button>
      </AuthHeading>

      <form onSubmit={handleSubmit} noValidate className={styles.otpForm}>
        <div dir="ltr" className={styles.otpInputs} role="group" aria-label="ارقام کد تأیید">
          {values.map((value, index) => (
            <input
              key={index}
              ref={(element) => { inputsRef.current[index] = element; }}
              value={toFa(value)}
              onChange={(event) => handleChange(index, event.target.value)}
              onKeyDown={(event) => handleKeyDown(index, event)}
              onPaste={(event) => handlePaste(index, event)}
              onFocus={(event) => event.target.select()}
              type="text"
              dir="ltr"
              inputMode="numeric"
              autoComplete={index === 0 ? "one-time-code" : "off"}
              maxLength={index === 0 ? length : 1}
              disabled={isBusy}
              data-filled={Boolean(value)}
              aria-label={`رقم ${toFa(String(index + 1))} کد تأیید`}
              aria-invalid={Boolean(error)}
              aria-describedby={error ? errorId : undefined}
            />
          ))}
        </div>

        <FieldError id={errorId} message={error} />

        <div className={styles.otpTools}>
          <AuthIcon name="clock" />
          {secondsLeft > 0 ? (
            <span>امکان ارسال مجدد کد پس از <strong>{formatTime(secondsLeft)}</strong></span>
          ) : (
            <button type="button" className={styles.link} onClick={handleResend} disabled={isBusy}>
              {resendLoading ? "در حال ارسال..." : "ارسال مجدد کد"}
            </button>
          )}
        </div>

        <AuthSubmit disabled={!isComplete || isBusy}>
          {loading ? "در حال بررسی..." : "تأیید و ادامه"}
        </AuthSubmit>
      </form>

      <button type="button" className={styles.otpBack} onClick={onBack} disabled={isBusy}>
        بازگشت به مرحله ثبت شماره <AuthIcon name="back" />
      </button>
    </>
  );
}
