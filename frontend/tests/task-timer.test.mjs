import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import ts from "typescript";

const source = fs.readFileSync(new URL("../src/lib/task-timer.ts", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
const exports = {};
vm.runInNewContext(code, { exports });
const { taskRemainingSeconds, taskCountdown } = exports;
const initial = { remainingSeconds: 7200, deadline: "2026-11-28T12:00:00Z", serverTime: "2026-11-28T10:00:00Z" };
const measuredAt = Date.parse(initial.serverTime);

test("uses the absolute API deadline even when the remaining-seconds snapshot differs", () => {
  const seconds = taskRemainingSeconds({ ...initial, remainingSeconds: 0 }, measuredAt);
  assert.equal(seconds, 7200);
  assert.equal(taskCountdown(seconds, 0), "۰۲:۰۰:۰۰");
  assert.equal(taskCountdown(seconds, 1000), "۰۱:۵۹:۵۹");
});

test("syncs a refreshed deadline to server time and accounts for elapsed browser time", () => {
  const refreshed = { ...initial, deadline: "2026-11-29T10:15:00Z", serverTime: "2026-11-28T10:15:00Z" };
  const seconds = taskRemainingSeconds(refreshed, Date.parse("2040-01-01"));
  assert.equal(seconds, 86400);
  assert.equal(taskCountdown(seconds, 13000), "۲۳:۵۹:۴۷");
  assert.equal(taskRemainingSeconds({ ...initial, serverTime: null }, measuredAt), 7200);
});

test("rounds down to whole seconds and stops at the deadline", () => {
  const seconds = taskRemainingSeconds({ ...initial, serverTime: "2026-11-28T11:59:58.500Z" }, measuredAt);
  assert.equal(seconds, 1.5);
  assert.equal(taskCountdown(seconds, 0), "۰۰:۰۰:۰۱");
  assert.equal(taskCountdown(seconds, 1500), "۰۰:۰۰:۰۰");
  assert.equal(taskRemainingSeconds({ ...initial, serverTime: "2026-11-28T12:01:00Z" }, measuredAt), 0);
  assert.equal(taskCountdown(60, 61000), "۰۰:۰۰:۰۰");
});

test("uses remaining seconds when a valid deadline is unavailable", () => {
  assert.equal(taskRemainingSeconds({ ...initial, deadline: null, remainingSeconds: 90 }, measuredAt), 90);
  assert.equal(taskRemainingSeconds({ ...initial, deadline: "invalid", remainingSeconds: 150000 }, measuredAt), 150000);
  assert.equal(taskRemainingSeconds({ ...initial, deadline: null, remainingSeconds: null }, measuredAt), null);
});
