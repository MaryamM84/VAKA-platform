import type { ComponentProps } from "react";
import { FieldError, SuccessIcon } from "@/components/ui/form-feedback";
import { AuthIcon } from "./AuthIcon";
import styles from "./AuthScreen.module.css";

type InputProps = Pick<ComponentProps<"input">, "value" | "onChange" | "onBlur"> & {
  id: string;
  error: string;
};

export function AuthPhoneField({
  id,
  error,
  valid,
  ...props
}: InputProps & { valid: boolean }) {
  return (
    <div className={styles.fieldGroup}>
      <label className={styles.field} data-invalid={Boolean(error)} data-valid={valid}>
        {valid ? <SuccessIcon className={styles.successIcon} /> : <AuthIcon name="phone" />}
        <input
          {...props}
          id={id}
          name="phone"
          type="tel"
          dir="ltr"
          inputMode="numeric"
          autoComplete="tel-national"
          maxLength={11}
          aria-label="شماره موبایل"
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : undefined}
          placeholder="شماره موبایل"
        />
        <span className={styles.prefix} dir="ltr" aria-hidden="true">
          <span className={styles.flag} /> +98
        </span>
      </label>
      <FieldError id={`${id}-error`} message={error} />
    </div>
  );
}

export function AuthPasswordField({
  id,
  name,
  label,
  error,
  autoComplete,
  visible,
  onToggle,
  ...props
}: InputProps & {
  name: string;
  label: string;
  autoComplete: "current-password" | "new-password";
  visible: boolean;
  onToggle: () => void;
}) {
  return (
    <div className={styles.fieldGroup}>
      <div className={styles.field} data-invalid={Boolean(error)}>
        <AuthIcon name="lock" />
        <input
          {...props}
          id={id}
          name={name}
          type={visible ? "text" : "password"}
          autoComplete={autoComplete}
          aria-label={label}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : undefined}
          placeholder={label}
        />
        <button
          type="button"
          className={styles.iconButton}
          onClick={onToggle}
          aria-label={`${visible ? "مخفی کردن" : "نمایش"} ${label}`}
          aria-pressed={visible}
        >
          <AuthIcon name={visible ? "eye" : "eyeOff"} />
        </button>
      </div>
      <FieldError id={`${id}-error`} message={error} />
    </div>
  );
}