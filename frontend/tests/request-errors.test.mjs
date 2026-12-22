import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript";

function load(name, imports = {}, fetch) {
  const source = fs.readFileSync(new URL(`../src/lib/${name}.ts`, import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2017 } }).outputText;
  const exports = {};
  vm.runInNewContext(code, {
    exports, fetch, Error, FormData, require: id => imports[id],
    process: { env: { NEXT_PUBLIC_API_BASE_URL: "https://example.test" } },
  });
  return exports;
}

const errors = load("request-errors");
const limited = () => new Response("Not JSON", { status: 429, headers: { "Retry-After": "75" } });

test("Retry-After supports seconds and HTTP dates, including missing and past values", () => {
  const now = Date.parse("2026-01-01T10:00:00Z");
  assert.equal(errors.retryDelay("60"), 60);
  assert.equal(errors.retryDelay("Thu, 01 Jan 2026 10:00:11 GMT", now), 11);
  assert.equal(errors.retryDelay("Thu, 01 Jan 2026 09:00:00 GMT", now), 0);
  for (const input of ["", null, "-2", "bad header"]) assert.equal(errors.retryDelay(input), null);
  assert.match(errors.rateLimitMessage(new Response()), /کمی بعد/);
});

test("task, dispute, upload, wallet and AI requests preserve 429 and show Persian delay", async () => {
  const api = load("task-api", {
    "./auth-api": { getAccessToken: () => "test" }, "./request-errors": errors,
  }, limited);
  for (const path of ["/api/tasks/", "/api/tasks/ai-consistency/", "/api/wallet/", "/api/disputes/", "/api/documents/"]) {
    await assert.rejects(api.apiRequest(path, { method: "POST", body: new FormData() }), {
      status: 429, message: /۱ دقیقه و ۱۵ ثانیه/,
    });
  }
});

test("authentication passes the proof for protected actions only and handles expired proofs", async () => {
  const requests = [];
  const auth = load("auth-api", { "./request-errors": errors }, async (url, init) => {
    requests.push(init.headers["X-Captcha-Token"]);
    return new Response("{}");
  });
  await auth.registerWithPassword("phone", "password", "password", "a");
  await auth.loginWithPassword("phone", "password", "b");
  await auth.sendLoginOtp("phone", "c");
  await auth.resendOtp("phone", "LOGIN", "d");
  await auth.verifyLoginOtp({ phone: "phone", code: "11111" });
  assert.deepEqual(requests, ["a", "b", "c", "d", undefined]);
  const expired = load("auth-api", { "./request-errors": errors }, async () =>
    Response.json({ error: { code: "captcha_invalid" } }, { status: 400 }));
  await assert.rejects(expired.sendLoginOtp("phone", "bad"), errors.CaptchaError);
  const throttled = load("auth-api", { "./request-errors": errors }, limited);
  await assert.rejects(throttled.sendLoginOtp("phone", "a"), /۱ دقیقه و ۱۵ ثانیه/);
});

test("CAPTCHA sends action only and verifies sorted, unique row-major indexes", async () => {
  const calls = [];
  const auth = load("auth-api", { "./request-errors": errors }, async (url, init) => {
    calls.push([new URL(url).pathname, JSON.parse(init.body)]);
    return Response.json(url.endsWith("/verify/")
      ? { token: "proof", expires_in: 300 }
      : { challenge: "id", kind: "bike", media: "data:image/png;base64,YQ==" });
  });
  const api = load("captcha-api", { "./auth-api": auth });
  for (const action of ["register", "password", "otp", "resend", "bid"]) {
    const puzzle = await api.fetchCaptcha(action, new AbortController().signal);
    const proof = await api.verifyCaptcha(puzzle.challenge, [15, 2, 0, 2]);
    assert.equal(proof.token, "proof");
    assert.equal(proof.expires_in, 300);
    assert.deepEqual(calls.splice(0), [
      ["/api/auth/captcha/", { action }],
      ["/api/auth/captcha/verify/", { challenge: "id", answer: "0,2,15" }],
    ]);
  }
  for (const cells of [[], [16], [-1], [1.5]]) {
    await assert.rejects(api.verifyCaptcha("id", cells));
  }
  assert.equal(calls.length, 0);
});

test("CAPTCHA rejects malformed images and missing or expired proofs", async () => {
  const api = load("captcha-api", { "./auth-api": { postJson: async () => ({}) } });
  await assert.rejects(api.fetchCaptcha("bid", new AbortController().signal), /تصویر کپچا/);
  await assert.rejects(api.verifyCaptcha("id", [0]), /تأیید کپچا/);
  for (const code of ["captcha_invalid", "captcha_expired", "captcha_required"]) {
    assert.throws(() => errors.checkCaptchaError({ error: { code } }), errors.CaptchaError);
  }
});

test("CAPTCHA reports unavailable service and preserves Retry-After", async () => {
  for (const status of [404, 503, 429]) {
    const auth = load("auth-api", { "./request-errors": errors },
      async () => status === 429 ? limited() : new Response("", { status }));
    const api = load("captcha-api", { "./auth-api": auth });
    await assert.rejects(api.fetchCaptcha("otp", new AbortController().signal),
      status === 429 ? /۱ دقیقه و ۱۵ ثانیه/ : /سرویس کپچا/);
  }
});
