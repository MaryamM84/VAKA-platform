
import { apiBlob, apiRequest } from "@/lib/task-api";

export type DisputeStatus =
  | "OPEN"
  | "UNDER_REVIEW"
  | "DECIDED"
  | "CLOSED";

export type DisputeDecision =
  | "FULL_RELEASE"
  | "FULL_REFUND"
  | "PARTIAL_SETTLEMENT";

export interface DisputeSummary {
  total: number;
  open: number;
  under_review: number;
  decided: number;
  closed: number;
}

export interface DisputeEvidence {
  evidence_id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  uploaded_by_user_id: string;
  created_at: string;
  url: string;
}

export interface Delivery {
  delivery_id: string;
  task_id: string;
  summary: string;
  evidence_urls: string[];
  created_at: string;
  status: string;
}

export interface ExpenseReceipt {
  receipt_id: string;
  mime_type: string;
  size_bytes: number;
  url?: string;
}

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
  receipts: ExpenseReceipt[];
}

export interface DisputeStatusHistory {
  history_id: string;
  from_status: DisputeStatus | null;
  to_status: DisputeStatus;
  changed_by_user_id: string | null;
  reason: string;
  metadata: unknown;
  created_at: string;
}

export interface Dispute {
  dispute_id: string;
  task_id: string;
  task_title: string;
  task_status: string;

  employer_name: string;
  executor_profile_id: string | null;
  executor_name: string | null;

  escrow_reservation_id: string;
  opened_by_user_id: string;

  subject: string;
  reason_code: string;
  description: string;

  status: DisputeStatus;
  escrow_status: string;

  held_amount: number;
  currency_code: string;

  delivery: Delivery | null;
  purchase_receipt_claims: ExpenseClaim[];
  evidence: DisputeEvidence[];
  status_history: DisputeStatusHistory[];

  decision: DisputeDecision | null;
  release_amount: number;
  refund_amount: number;
  decision_reason: string;

  decided_by_user_id: string | null;
  decided_at: string | null;
  closed_at: string | null;

  settlement: {
    settlement_id: string;
    strategy: string;
    held_amount: number;
    released_amount: number;
    refunded_amount: number;
    worker_credit_amount: number;
    platform_fee_amount: number;
    currency_code: string;
    reason: string;
    created_at: string;
    ledger_entries: unknown[];
  } | null;

  created_at: string;
  updated_at: string;
}

export interface DisputeListResponse {
  count: number;
  next: string | null;
  previous: string | null;
  summary: DisputeSummary;
  results: Dispute[];
}

export interface DisputeDecisionInput {
  decision: DisputeDecision;
  decision_reason: string;
  release_amount?: number;
  refund_amount?: number;
}

export interface DisputeDecisionResponse {
  dispute_id: string;
  task_id: string;
  status: string;
  decision: string;
  escrow_status: string;
  held_amount: number;
  release_amount: number;
  refund_amount: number;
  currency_code: string;
  settlement_id: string;
  decision_reason: string;
  decided_at: string;
}


/**
 * Fetches a private dispute/delivery file through the authenticated API client.
 * Only URLs belonging to the configured API origin are accepted, so the JWT is
 * never forwarded to an unrelated host.
 */
export async function getDisputeFile(url: string): Promise<Blob> {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!apiBase) {
    throw new Error("آدرس API تنظیم نشده است.");
  }

  let apiOrigin: string;
  let fileUrl: URL;

  try {
    apiOrigin = new URL(apiBase).origin;
    fileUrl = new URL(url, apiBase);
  } catch {
    throw new Error("آدرس فایل معتبر نیست.");
  }

  if (fileUrl.origin !== apiOrigin) {
    throw new Error("برای حفظ امنیت، فقط فایل‌های میزبانی‌شده روی سرور واکا قابل دریافت هستند.");
  }

  return apiBlob(`${fileUrl.pathname}${fileUrl.search}`);
}

const BASE = "/api/arbiter/disputes/";

export async function getDisputes(
  page: number,
  status: string,
  search: string,
  signal?: AbortSignal
): Promise<DisputeListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: "10",
  });

  if (status !== "ALL") {
    params.set("status", status);
  }

  if (search.trim()) {
    params.set("search", search.trim());
  }

  return apiRequest<DisputeListResponse>(
    `${BASE}?${params.toString()}`,
    { signal }
  );
}

export function getDispute(
  disputeId: string,
  signal?: AbortSignal
): Promise<Dispute> {
  return apiRequest<Dispute>(
    `${BASE}${encodeURIComponent(disputeId)}/`,
    { signal }
  );
}

export function startDisputeReview(
  disputeId: string
): Promise<Dispute> {
  return apiRequest<Dispute>(
    `${BASE}${encodeURIComponent(disputeId)}/start-review/`,
    { method: "POST" }
  );
}

export function submitDisputeDecision(
  disputeId: string,
  payload: DisputeDecisionInput
): Promise<DisputeDecisionResponse> {
  const idempotencyKey = crypto.randomUUID();

  return apiRequest<DisputeDecisionResponse>(
    `${BASE}${encodeURIComponent(disputeId)}/decision/`,
    {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(payload),
    }
  );
}

export function closeDispute(
  disputeId: string
): Promise<Dispute> {
  return apiRequest<Dispute>(
    `${BASE}${encodeURIComponent(disputeId)}/close/`,
    { method: "POST" }
  );
}
