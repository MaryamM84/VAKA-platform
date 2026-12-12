import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript";

const source = fs.readFileSync(new URL("../src/lib/task-payload.ts", import.meta.url), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
const exports = {};
vm.runInNewContext(code, { exports });
const { buildTaskCreatePayload } = exports;

const form = {
  categoryId: "category",
  requiredSkills: [],
  title: "Repair",
  description: "Repair the tap",
  deliveryCriteria: "The tap no longer leaks",
  estimatedDurationMinutes: "30",
  wageBudgetAmount: "۲۵۰٬۰۰۰",
  goodsPurchaseRequired: "true",
  itemCostCapAmount: "١٠٠٬٠٠٠",
  invoiceRequired: "true",
  executionStartTime: "2026-12-10T12:00",
  executionWindowEndAt: "2026-12-10T13:00",
  proposalDeadlineAt: "2026-12-10T11:00",
};

test("sends the wage and purchase cap in rials while leaving duration in minutes", () => {
  const payload = buildTaskCreatePayload(form);
  assert.equal(payload.wage_budget_amount, 2_500_000);
  assert.equal(payload.item_cost_cap_amount, 1_000_000);
  assert.equal(payload.estimated_duration_minutes, 30);
});

test("keeps the purchase cap null when no purchase is required", () => {
  const payload = buildTaskCreatePayload({ ...form, goodsPurchaseRequired: "false" });
  assert.equal(payload.item_cost_cap_amount, null);
});

test("rejects amounts that cannot be represented as safe integers in rials", () => {
  assert.throws(() => buildTaskCreatePayload({ ...form, wageBudgetAmount: "900719925474100" }));
});
