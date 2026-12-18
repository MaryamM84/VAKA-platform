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
