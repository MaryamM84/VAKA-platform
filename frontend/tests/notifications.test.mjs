import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import ts from "typescript";

const source = fs.readFileSync(new URL("../src/lib/notifications.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
});
const at = "2026-01-01T10:00:00Z";

function client(api) {
  const exports = {};
  vm.runInNewContext(outputText, { exports, require: () => api });
  return exports;
}

test("delivery review and mission tracking stay distinct and the prompt clears after completion", async () => {
  const task = { task_id: "a", status: "SUBMITTED", updated_at: at };
  const { feeds } = client({ getEmployerTasks: async () => [task] }).sources(false);
  const [delivery] = (await feeds.tasks()).items;
  assert.equal(delivery.pending, true);
  assert.equal(delivery.review, "/employer/tasks/a/review");
  assert.equal(delivery.href, "/employer/tasks/a/tracking");
  task.status = "COMPLETED";
  const [completed] = (await feeds.tasks()).items;
  assert.equal(completed.pending, false);
  assert.equal(completed.review, undefined);
  assert.notEqual(completed.id, delivery.id);
});

test("wallet pagination uses the profile wallet and displays rials as tomans", async () => {
  const { pages } = client({
    getWalletTransactions: async page => ({
      next: page === 1 ? "next" : null,
      results: [{ transaction_id: "abc", amount: 3500000, currency_code: "IRR", created_at: at }],
    }),
  }).sources(false);
  const first = await pages(1);
  assert.equal(first.more, true);
  assert.equal(first.items[0].href, "/profile/wallet");
  assert.equal(first.items[0].subject, "۳۵۰٬۰۰۰ تومان");
  assert.equal((await pages(2)).more, false);
});

test("admin feeds open the exact dispute and pending verification without loading user feeds", async () => {
  const { feeds, pages } = client({
    getDisputes: async () => ({ results: [{ dispute_id: "d", status: "OPEN", created_at: at }] }),
    listApplications: async () => [
      { verification_status: "APPROVED" },
      { verification_status: "PENDING", application_submitted_at: at, executor_profile_id: "e", applicant: {full_name:"test"} },
    ],
  }).sources(true);
  assert.deepEqual(Object.keys(feeds), ["applications"]);
  assert.equal((await pages(1)).items[0].href, "/admin/disputes/d");
  assert.equal((await feeds.applications()).items[0].href, "/admin/worker-verifications/e");
});

test("repeated responses are deduplicated and invalid timestamps are discarded", () => {
  const first = { id: "1", at };
  const second = { id: "2", at: "2026-01-02T00:00:00Z" };
  const items = client({}).mergeNotices([{ items: [first] }, { items: [first, second, { id: "3" }] }]);
  assert.deepEqual(Array.from(items, item => item.id), ["2", "1"]);
});

test("only approved workers receive live recommendations, never demo tasks", async () => {
  let approved = false;
  let demo = true;
  let calls = 0;
  const api = client({
    getMyProfile: async () => ({ verification_status: approved ? "APPROVED" : "PENDING" }),
    apiRequest: async () => {
      calls++;
      return { is_demo: demo, as_of: at, recommendations: [{ task_id: "x" }] };
    },
  });
  const { feeds } = api.sources(false);
  assert.equal((await feeds.matches()).items.length, 0);
  assert.equal(calls, 0);
  approved = true;
  assert.equal((await feeds.matches()).items.length, 0);
  await feeds.matches();
  assert.equal(calls, 1);
  demo = false;
  assert.equal((await api.sources(false).feeds.matches()).items[0].href, "/marketplace/tasks/x");
});
