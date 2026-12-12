import { apiBlob, apiRequest, readAllPages } from "@/lib/task-api";

export interface ExpenseClaim {
  claim_id: string;
  task_id: string;
  executor_profile_id: string;
  amount_irr: number;
  currency_code: string;
  description: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  created_at: string;
  reviewed_at: string | null;
  rejection_reason: string;
  receipts: {
    receipt_id: string;
    mime_type: string;
    size_bytes: number;
    url: string;
  }[];
}

const base = (taskId: string) =>
  `/api/tasks/${encodeURIComponent(taskId)}/expense-claims/`;

export function getExpenseClaims(
  taskId: string,
  signal?: AbortSignal
): Promise<ExpenseClaim[]> {
  return readAllPages<ExpenseClaim>(base(taskId), signal);
}

export function createExpenseClaim(
  taskId: string,
  amountIrr: number,
  description: string,
  files: File[]
) {
  const body = new FormData();
  body.append("amount_irr", String(amountIrr));
  body.append("description", description);
  files.forEach((file) => body.append("receipts", file));

  return apiRequest<ExpenseClaim>(base(taskId), {
    method: "POST",
    body,
  });
}

export function decideExpenseClaim(
  taskId: string,
  claimId: string,
  decision: "approve" | "reject",
  reason?: string
) {
  return apiRequest<ExpenseClaim>(
    `${base(taskId)}${encodeURIComponent(claimId)}/${decision}/`,
    {
      method: "POST",
      ...(decision === "reject"
        ? { body: JSON.stringify({ reason }) }
        : { headers: { "Idempotency-Key": `expense-approval-${claimId}` } }),
    }
  );
}

export function getExpenseReceipt(
  taskId: string,
  claimId: string,
  receiptId: string,
  signal?: AbortSignal
) {
  return apiBlob(
    `${base(taskId)}${encodeURIComponent(claimId)}/receipts/${encodeURIComponent(receiptId)}/`,
    { signal }
  );
}

export async function assertNewExpenseReceipts(taskId: string, files: File[]) {
  const claims = await getExpenseClaims(taskId);
  const uploads = await Promise.all(files.map(async file => new Uint8Array(await file.arrayBuffer())));
  for (const claim of claims) {
    if (claim.status === "REJECTED") continue;
    for (const receipt of claim.receipts) {
      const candidates = uploads.filter(upload => upload.byteLength === receipt.size_bytes);
      if (!candidates.length) continue;
      const blob = await getExpenseReceipt(taskId, claim.claim_id, receipt.receipt_id);
      const previous = new Uint8Array(await blob.arrayBuffer());
      if (candidates.some(upload => upload.length === previous.length && upload.every((byte, index) => byte === previous[index]))) {
        throw new Error(claim.status === "APPROVED" ? "این فاکتور قبلاً بازپرداخت شده است." : "این فاکتور قبلاً برای بررسی ثبت شده است.");
      }
    }
  }
}
