"use client";

import { getLoginDestination } from "@/lib/admin-api";
import { useCaptcha } from "@/components/auth/CaptchaWidget";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthPasswordField, AuthPhoneField } from "@/components/auth/AuthFields";
import { AuthIcon } from "@/components/auth/AuthIcon";
import {
  AuthHeading,
  AuthSelectionHighlight,
  AuthSubmit,
} from "@/components/auth/AuthScreen";
import styles from "@/components/auth/AuthScreen.module.css";
import OtpVerification from "@/components/auth/OtpVerification";
import {
  FieldError,
  normalizePhone,
  toFa,
  validatePhone,
} from "@/components/ui/form-feedback";
import {
  loginWithPassword,
  resendOtp,
  saveAuthSession,
  sendLoginOtp,
  verifyLoginOtp,
} from "@/lib/auth-api";

const loginMethods = [
  { value: "password", icon: "lock", label: "ورود با رمز عبور" },
  { value: "sms", icon: "chat", label: "پیامک یک‌بارمصرف" },
] as const;

type LoginMethod = (typeof loginMethods)[number]["value"];
type LoginStep = "form" | "otp";

const validatePassword = (value: string) =>
  value ? "" : "رمز عبور الزامی است";

function getErrorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "در انجام درخواست خطایی رخ داد. دوباره تلاش کنید.";
}

export default function LoginPage() {
  const router = useRouter();
  const captcha = useCaptcha();
  const [step, setStep] = useState<LoginStep>("form");
  const [method, setMethod] = useState<LoginMethod>("password");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [touched, setTouched] = useState({ phone: false, password: false });
  const [formError, setFormError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [otpLoading, setOtpLoading] = useState(false);
  const [resendLoading, setResendLoading] = useState(false);
  const [otpError, setOtpError] = useState("");

  const phoneError = touched.phone ? validatePhone(phone) : "";
  const passwordError =
    method === "password" && touched.password ? validatePassword(password) : "";

  function changeMethod(next: LoginMethod) {
    setMethod(next);
    setFormError("");
    setTouched((current) => ({ ...current, password: false }));
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;
    setFormError("");
    setTouched({ phone: true, password: true });

    if (validatePhone(phone)) return;
    if (method === "password" && validatePassword(password)) return;

    setIsSubmitting(true);
    try {
      if (method === "sms") {
        const sent = await captcha.run("otp", (token) => sendLoginOtp(phone, token));
        if (sent === null) return;
        setOtpError("");
        setStep("otp");
        return;
      }

      const auth = await captcha.run("password", (token) => loginWithPassword(phone, password, token));
      if (!auth) return;
      saveAuthSession(auth, remember);
      router.replace(await getLoginDestination());
    } catch (error) {
      setFormError(getErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleVerifyOtp(code: string) {
    setOtpLoading(true);
    setOtpError("");
    try {
      const auth = await verifyLoginOtp({ phone, code });
      saveAuthSession(auth, remember);
      router.replace(await getLoginDestination());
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
      const sent = await captcha.run("resend", (token) => resendOtp(phone, "LOGIN", token));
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
          <AuthHeading title="خوش آمدید">برای ادامه، وارد حساب کاربری خود شوید.</AuthHeading>

          <div className={`${styles.tabs} ${styles.methods}`} role="group" aria-label="روش ورود">
            {loginMethods.map(({ value, icon, label }) => (
              <button key={value} type="button" aria-pressed={method === value} onClick={() => changeMethod(value)}>
                <AuthIcon name={icon} /> {label}
              </button>
            ))}
            <AuthSelectionHighlight options={loginMethods} secondSelected={method === "sms"} />
          </div>

          <form onSubmit={handleSubmit} noValidate>
            <AuthPhoneField
              id="login-phone"
              value={toFa(phone)}
              onChange={(event) => setPhone(normalizePhone(event.target.value))}
              onBlur={() => setTouched((current) => ({ ...current, phone: true }))}
              error={phoneError}
              valid={touched.phone && !phoneError && phone.length === 11}
            />

            <div className={styles.passwordFields} data-expanded={method === "password"}>
              <fieldset className={styles.passwordFieldsBody} inert={method === "sms"} disabled={method === "sms"}>
                <AuthPasswordField
                  id="login-password"
                  name="password"
                  label="رمز عبور"
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  onBlur={() => setTouched((current) => ({ ...current, password: true }))}
                  error={passwordError}
                  visible={showPassword}
                  onToggle={() => setShowPassword((current) => !current)}
                />

                <div className={styles.options}>
                  <button type="button" className={styles.link} onClick={() => changeMethod("sms")}>
                    فراموشی رمز عبور؟
                  </button>
                  <label className={styles.check}>
                    <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
                    مرا به خاطر بسپار
                  </label>
                </div>
              </fieldset>
            </div>

            {formError && <div className={styles.formNotice}><FieldError message={formError} /></div>}
            <AuthSubmit disabled={isSubmitting}>
              {isSubmitting ? "در حال ارسال..." : method === "password" ? "ورود" : "دریافت کد تأیید"}
            </AuthSubmit>
          </form>

          <div className={styles.divider}>با روش‌های دیگر وارد شوید</div>
          <div className={styles.alternatives}>
            <button type="button" className={styles.alternative} disabled title="ورود با شناسه کاربری در دسترس نیست">
              <span><AuthIcon name="id" /></span> شناسه کاربری
            </button>
            <button type="button" className={styles.alternative} onClick={() => changeMethod("sms")}>
              <span><AuthIcon name="chat" /></span> پیامک
            </button>
            <button type="button" className={styles.alternative} disabled title="ورود با اثر انگشت در دسترس نیست">
              <span><AuthIcon name="fingerprint" /></span> اثر انگشت
            </button>
          </div>
        </>
      )}
    </>
  );
}
