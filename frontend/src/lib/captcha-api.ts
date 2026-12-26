import { postJson } from "./auth-api";

export type CaptchaAction = "register" | "password" | "otp" | "resend" | "bid";
export type CaptchaProof = { token: string; expires_in: number };

export const labels = {
  light: "چراغ راهنمایی",
  bike: "دوچرخه",
  package: "بسته",
  laptop: "لپ‌تاپ",
  van: "خودروی ون",
};

export type CaptchaChallenge = {
  challenge: string;
  action: CaptchaAction;
  fallback_available: boolean;
} & (
  | { provider: "google_recaptcha_v2"; site_key: string }
  | { provider: "vaka_image"; kind: keyof typeof labels; media: string }
);

export async function fetchCaptcha(
  action: CaptchaAction,
  signal: AbortSignal,
  local = false,
) {
  const data = await postJson<CaptchaChallenge>(
    "/api/auth/captcha/",
    local ? { action, provider: "vaka_image" } : { action },
    undefined,
    signal,
  );
  if (
    typeof data?.challenge !== "string" ||
    !data.challenge.trim() ||
    data.challenge.length > 36 ||
    data.action !== action ||
    typeof data.fallback_available !== "boolean"
  ) {
    throw new Error("اطلاعات کپچا معتبر نیست. دوباره تلاش کنید.");
  }
  if (data.provider === "google_recaptcha_v2" && !local) {
    const siteKey = process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY?.trim() ||
      (typeof data.site_key === "string" ? data.site_key.trim() : "");
    if (!siteKey) {
      throw new Error("تنظیمات کپچای گوگل معتبر نیست.");
    }
    return { ...data, site_key: siteKey };
  }
  if (
    data.provider !== "vaka_image" ||
    typeof data.kind !== "string" ||
    !Object.hasOwn(labels, data.kind) ||
    typeof data.media !== "string" ||
    !/^data:image\/(?:jpeg|png|svg\+xml);base64,[A-Za-z0-9+/]+={0,2}$/.test(data.media)
  ) {
    throw new Error("تصویر کپچا معتبر نیست. معمای جدید دریافت کنید.");
  }
  return data;
}

export async function verifyCaptcha(
  puzzle: CaptchaChallenge,
  response: string | readonly number[],
) {
  const { provider, action, challenge } = puzzle;
  let solution: { token: string } | { answer: string };
  if (provider === "google_recaptcha_v2") {
    if (typeof response !== "string" || !response.trim() || response.length > 4096) {
      throw new Error("تأیید گوگل را تکمیل کنید.");
    }
    solution = { token: response };
  } else {
    if (typeof response === "string") throw new Error("پاسخ تصویر معتبر نیست.");
    // The API numbers cells from the top left even when the page is RTL.
    const indexes = [...new Set(response)].sort((a, b) => a - b);
    if (!indexes.length || indexes.some((i) => !Number.isInteger(i) || i < 0 || i > 15)) {
      throw new Error("خانه‌های تصویر را انتخاب کنید.");
    }
    solution = { answer: indexes.join(",") };
  }
  const proof = await postJson<CaptchaProof & { provider: string }>(
    "/api/auth/captcha/verify/",
    { provider, action, challenge, ...solution },
  );
  if (
    proof?.provider !== provider ||
    typeof proof.token !== "string" ||
    !proof.token.trim() ||
    !Number.isSafeInteger(proof.expires_in) ||
    proof.expires_in <= 0
  ) {
    throw new Error("تأیید کپچا انجام نشد. معمای جدید دریافت کنید.");
  }
  return proof;
}
