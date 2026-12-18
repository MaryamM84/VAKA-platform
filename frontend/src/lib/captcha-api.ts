import { postJson } from "./auth-api";

export type CaptchaAction = "register" | "password" | "otp" | "resend" | "bid";
export type CaptchaProof = { token: string; expires_in: number };
export type CaptchaChallenge = {
  challenge: string;
  kind: "light" | "bike";
  media: string;
};

export async function fetchCaptcha(action: CaptchaAction, signal: AbortSignal) {
  const data = await postJson<CaptchaChallenge>(
    "/api/auth/captcha/",
    { action },
    undefined,
    signal,
  );
  if (
    typeof data?.challenge !== "string" ||
    !data.challenge.trim() ||
    data.challenge.length > 36 ||
    !["light", "bike"].includes(data.kind) ||
    typeof data.media !== "string" ||
    !/^data:image\/(?:png|svg\+xml);base64,[A-Za-z0-9+/]+=*$/.test(data.media)
  ) {
    throw new Error("تصویر کپچا معتبر نیست. معمای جدید دریافت کنید.");
  }
  return data;
}

export async function verifyCaptcha(
  challenge: string,
  cells: readonly number[],
) {
  // The API numbers cells from the top left even when the page is RTL.
  const indexes = [...new Set(cells)].sort((a, b) => a - b);
  if (
    !indexes.length ||
    indexes.some((i) => !Number.isInteger(i) || i < 0 || i > 15)
  ) {
    throw new Error("خانه‌های تصویر را انتخاب کنید.");
  }
  const proof = await postJson<CaptchaProof>("/api/auth/captcha/verify/", {
    challenge,
    answer: indexes.join(","),
  });
  if (
    typeof proof?.token !== "string" ||
    !proof.token.trim() ||
    !Number.isSafeInteger(proof.expires_in) ||
    proof.expires_in <= 0
  ) {
    throw new Error("تأیید کپچا انجام نشد. معمای جدید دریافت کنید.");
  }
  return proof;
}
