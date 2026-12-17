"use client";

import Link from "next/link";
import { useCaptcha } from "@/components/auth/CaptchaWidget";
import { useRouter } from "next/navigation";
import { CaptchaError } from "@/lib/request-errors";
import { useEffect, useState } from "react";
import { AuthPasswordField, AuthPhoneField } from "@/components/auth/AuthFields";
import { AuthHeading, AuthSubmit } from "@/components/auth/AuthScreen";
import styles from "@/components/auth/AuthScreen.module.css";
import OtpVerification from "@/components/auth/OtpVerification";
import {
  FieldError,
  normalizePhone,
  toFa,
  validatePhone,
} from "@/components/ui/form-feedback";
import {
  getAuthRedirectPath,
  registerWithPassword,
  resendOtp,
  saveAuthSession,
  verifyRegistrationOtp,
} from "@/lib/auth-api";

type RegisterStep = "form" | "otp";

function validatePassword(value: string) {
  if (!value) return "رمز عبور الزامی است";
  if (value.length < 8) return "رمز عبور باید حداقل ۸ کاراکتر باشد";
  return "";
}

function getErrorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "در انجام درخواست خطایی رخ داد. دوباره تلاش کنید.";
}

export default function RegisterPage() {
  const router = useRouter();
  const captcha = useCaptcha();
  const [step, setStep] = useState<RegisterStep>("form");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showPasswordConfirm, setShowPasswordConfirm] = useState(false);
  const [proof, setProof] = useState<{ token: string; until: number } | null>(null);
  const accepted = !!proof || captcha.action === "register";
  const [touched, setTouched] = useState({
    phone: false,
    password: false,
    passwordConfirm: false,
  });
  const [submitted, setSubmitted] = useState(false);
  const [formError, setFormError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [otpLoading, setOtpLoading] = useState(false);
  const [resendLoading, setResendLoading] = useState(false);
  const [otpError, setOtpError] = useState("");

  async function acceptTerms() {
    setFormError("");
    setSubmitted(false);
    setProof(null);
    const result = await captcha.request("register");
    if (result) {
      setProof({ token: result.token, until: Date.now() + result.expires_in * 1000 });
    }
  }

  useEffect(() => {
    if (!proof || isSubmitting) return;
    const timer = window.setTimeout(() => {
      setProof(null);
      setFormError("مهلت کپچا تمام شد. برای ادامه دوباره تیک را بزنید.");
    }, Math.max(0, proof.until - Date.now()));
    return () => window.clearTimeout(timer);
  }, [proof, isSubmitting]);

  const phoneError = touched.phone ? validatePhone(phone) : "";
  const passwordError = touched.password ? validatePassword(password) : "";
  const passwordConfirmError = touched.passwordConfirm
    ? !passwordConfirm
      ? "تکرار رمز عبور الزامی است"
      : passwordConfirm !== password
        ? "تکرار رمز عبور با رمز عبور یکسان نیست"
        : ""
    : "";
  const termsError = submitted
    ? "برای ادامه باید قوانین و شرایط استفاده را بپذیرید."
    : "";

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    setSubmitted(true);
    setTouched({ phone: true, password: true, passwordConfirm: true });

    if (
      validatePhone(phone) ||
      validatePassword(password) ||
      !passwordConfirm ||
      passwordConfirm !== password ||
      !proof || isSubmitting
    ) {
      return;
    }

    if (proof.until <= Date.now()) {
      await acceptTerms();
      return;
    }
    setIsSubmitting(true);
    try {
      const result = await registerWithPassword(phone, password, passwordConfirm, proof.token);
      if (!result?.requires_verification) {
        throw new Error(
          result?.detail ||
            "ثبت‌نام انجام شد، اما سرور فرایند تأیید شماره را فعال نکرده است. وضعیت API را بررسی کنید."
        );
      }

      setProof(null);
      setOtpError("");
      setStep("otp");
    } catch (error) {
      setProof(null);
      setSubmitted(false);
      if (error instanceof CaptchaError) await acceptTerms();
      else setFormError(getErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleVerifyOtp(code: string) {
    setOtpLoading(true);
    setOtpError("");
    try {
      const auth = await verifyRegistrationOtp({ phone, code });
      saveAuthSession(auth, false);
      router.replace(getAuthRedirectPath());
    } catch (error) {
      setOtpError(getErrorMessage(error));
    } finally {
      setOtpLoading(false);
    }
  }

  async function handleResendOtp(): Promise<boolean> {
    setResendLoading(true);
    setOtpError("");
    try {
      const sent = await captcha.run("resend", (token) => resendOtp(phone, "REGISTER", token));
      return sent !== null;
    } catch (error) {
      setOtpError(getErrorMessage(error));
      return false;
    } finally {
      setResendLoading(false);
    }
  }

  return (
    <>
      {captcha.widget}
      {step === "otp" ? (
        <OtpVerification
          phone={phone}
          length={5}
          loading={otpLoading}
          resendLoading={resendLoading}
          error={otpError}
          onVerify={handleVerifyOtp}
          onResend={handleResendOtp}
          onBack={() => setStep("form")}
        />
      ) : (
        <>
          <AuthHeading title="به واکا بپیوندید">برای ساخت حساب کاربری، اطلاعات خود را وارد کنید.</AuthHeading>

          <form onSubmit={handleSubmit} noValidate>
            <AuthPhoneField
              id="register-phone"
              value={toFa(phone)}
              onChange={(event) => setPhone(normalizePhone(event.target.value))}
              onBlur={() => setTouched((current) => ({ ...current, phone: true }))}
              error={phoneError}
              valid={touched.phone && !phoneError && phone.length === 11}
            />

            <AuthPasswordField
              id="register-password"
              name="password"
              label="رمز عبور"
              autoComplete="new-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              onBlur={() => setTouched((current) => ({ ...current, password: true }))}
              error={passwordError}
              visible={showPassword}
              onToggle={() => setShowPassword((current) => !current)}
            />

            <AuthPasswordField
              id="register-password-confirm"
              name="password_confirm"
              label="تکرار رمز عبور"
              autoComplete="new-password"
              value={passwordConfirm}
              onChange={(event) => setPasswordConfirm(event.target.value)}
              onBlur={() => setTouched((current) => ({ ...current, passwordConfirm: true }))}
              error={passwordConfirmError}
              visible={showPasswordConfirm}
              onToggle={() => setShowPasswordConfirm((current) => !current)}
            />

            <div className={styles.options}>
              <div>
                <label className={styles.check}>
                  <input
                    type="checkbox"
                    checked={accepted}
                    disabled={isSubmitting}
                    onChange={(event) => event.target.checked ? void acceptTerms() : setProof(null)}
                    aria-invalid={!accepted && Boolean(termsError)}
                    aria-describedby={accepted ? undefined : termsError ? "register-terms-error" : "register-terms-hint"}
                  />
                  <span>ربات نیستم و <Link href="/terms" target="_blank" rel="noopener noreferrer" className={styles.link}><strong>قوانین و حریم خصوصی</strong></Link> را می‌پذیرم.</span>
                </label>
                <div className={styles.termsFeedback} data-expanded={!accepted} inert={accepted}>
                  <div className={styles.termsFeedbackBody}>
                    <FieldError id="register-terms-error" message={termsError} />
                    <p id="register-terms-hint" className={styles.termsHint}>برای ادامه، تیک را بزنید و کپچا را انجام دهید.</p>
                  </div>
                </div>
              </div>
            </div>

            {formError && <div className={styles.formNotice}><FieldError message={formError} /></div>}
            <AuthSubmit disabled={isSubmitting || !proof}>
              {isSubmitting ? "در حال ثبت‌نام..." : "ایجاد حساب کاربری"}
            </AuthSubmit>
          </form>
        </>
      )}
    </>
  );
}
