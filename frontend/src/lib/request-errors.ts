export class RateLimitError extends Error {}

export class CaptchaError extends Error {
  constructor() {
    super("پاسخ کپچا معتبر نیست یا زمان آن تمام شده است. دوباره تلاش کنید.");
    this.name = "CaptchaError";
  }
}

export function retryDelay(
  value: string | null,
  now = Date.now(),
): number | null {
  const raw = value?.trim();
  if (!raw) return null;
  if (/^\d+$/.test(raw)) {
    const seconds = Number(raw);
    return Number.isSafeInteger(seconds) ? seconds : null;
  }
  if (!/[a-z]/i.test(raw)) return null;
  const time = Date.parse(raw);
  return Number.isFinite(time)
    ? Math.max(0, Math.ceil((time - now) / 1000))
    : null;
}

export function rateLimitMessage(response: Response): string {
  const seconds = retryDelay(response.headers.get("Retry-After"));
  const prefix = "تعداد درخواست‌ها بیش از حد مجاز است.";
  if (seconds === null) return prefix + " کمی بعد دوباره تلاش کنید.";
  if (!seconds) return prefix + " اکنون می‌توانید دوباره تلاش کنید.";
  const minutes = Math.floor(seconds / 60);
  const duration = [
    minutes && minutes.toLocaleString("fa-IR") + " دقیقه",
    seconds % 60 && (seconds % 60).toLocaleString("fa-IR") + " ثانیه",
  ]
    .filter(Boolean)
    .join(" و ");
  return prefix + " " + duration + " دیگر دوباره تلاش کنید.";
}

export function checkCaptchaError(payload: unknown) {
  const data = payload as { error?: { code?: string }; code?: string } | null;
  if (
    /^captcha_(invalid|expired|required)$/.test(
      data?.error?.code ?? data?.code ?? "",
    )
  ) {
    throw new CaptchaError();
  }
}
