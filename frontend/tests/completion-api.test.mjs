import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript";

function load(module, imports) {
  const source = fs.readFileSync(new URL(`../src/lib/${module}.ts`, import.meta.url), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
  const exports = {};
  vm.runInNewContext(code, { exports, require: name => imports[name] });
  return exports;
}

test("worker completion subtracts reimbursed receipts from escrow while keeping pending claims separate", async () => {
  const { getCompletionFinance } = load("completion-api", {
    "./task-api": {},
    "./assigned-tasks": { getAssignedTask: async () => ({
      title: "Repair", status: "IN_PROGRESS", employer_name: "Employer", currency: "IRR",
      wage: 2000, purchase_budget: 1000, secured_amount: 3200, net_worker_amount: 1900,
    }) },
    "./expense-api": { getExpenseClaims: async () => [
      { status: "APPROVED", amount_irr: 300 },
      { status: "PENDING", amount_irr: 200 },
      { status: "REJECTED", amount_irr: 100 },
    ] },
  });
  const result = await getCompletionFinance("task", "worker", new AbortController().signal);
  assert.equal(result.held, 2900);
  assert.equal(result.reimbursed, 300);
  assert.equal(result.pending, 200);
  assert.equal(result.unused_purchase_budget, 700);
  assert.equal(result.worker_net_wage, 1900);
});

test("expense checks reject exact receipt reuploads and allow corrected rejected claims", async () => {
  let status = "APPROVED";
  const downloaded = new Blob(["abc"]);
  const { assertNewExpenseReceipts } = load("expense-api", {
    "@/lib/task-api": {
      readAllPages: async () => [{ status, claim_id: "claim", receipts: [{ receipt_id: "receipt", size_bytes: 3 }] }],
      apiBlob: async () => downloaded,
    },
  });
  await assert.rejects(() => assertNewExpenseReceipts("task", [new Blob(["abc"])]));
  await assert.doesNotReject(() => assertNewExpenseReceipts("task", [new Blob(["xyz"])]));
  status = "REJECTED";
  await assert.doesNotReject(() => assertNewExpenseReceipts("task", [new Blob(["abc"])]));
});
