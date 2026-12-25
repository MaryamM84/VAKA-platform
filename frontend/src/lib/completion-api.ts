import { apiBlob, apiRequest, readAllPages } from "./task-api";
import type { Delivery } from "./executor-api";
import { getAssignedTask } from "./assigned-tasks";
import { getAssignedExecutor, getEmployerTasks, getTaskBids } from "./employer-api";
import { getExpenseClaims } from "./expense-api";
import { getMyProfile } from "./profile-api";
import type { WalletTransaction } from "./wallet-api";

export interface EvidenceFile {
  evidence_id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
}

export interface CompletionFinance {
  task_title: string;
  task_status: string;
  employer_name: string;
  executor_name: string;
  currency_code: string;
  started_at: string | null;
  counterparty_avatar: string | null;
  counterparty_rating?: number | null;
  counterparty_completed?: number | null;
  counterparty_verified?: boolean;
  counterparty_profile?: string | null;
  conversation_url?: string | null;
  executor_profile_id: string | null;
  agreed_wage: number;
  purchase_budget: number;
  reimbursed: number;
  pending: number;
  claims_count?: number;
  held: number | null;
  worker_net_wage: number | null;
  unused_purchase_budget: number;
  employer_refund: number | null;
}

export interface Dispute {
  dispute_id: string;
  task_status?: string;
  task_title: string;
  employer_name: string;
  executor_name: string | null;
  subject: string;
  reason_code: string;
  description: string;
  status: string;
  escrow_status: string;
  held_amount: number;
  currency_code: string;
  created_at: string;
  evidence: EvidenceFile[];
  decision: string | null;
  decision_reason: string | null;
  decided_at: string | null;
  release_amount: number | null;
  refund_amount: number | null;
  settlement: { worker_credit_amount: number; refunded_amount: number } | null;
}

const taskPath = (id: string) => `/api/tasks/${encodeURIComponent(id)}`;
const employerPath = (id: string) => `/api/employer/tasks/${encodeURIComponent(id)}`;

async function ledgerAmount(id: string, type: string, signal: AbortSignal) {
  const entries = await readAllPages<WalletTransaction>(
    `/api/wallet/transactions/?type=${type}&status=SUCCEEDED&page_size=100`, signal,
  );
  return entries.find(entry => entry.task_id === id)?.amount ?? null;
}

export async function getCompletionFinance(id: string, mode: "worker" | "employer", signal: AbortSignal): Promise<CompletionFinance> {
  const claimsRequest = getExpenseClaims(id, signal);
  const amounts = (claims: Awaited<typeof claimsRequest>) => ({
    claims_count: claims.length,
    reimbursed: claims.filter(claim => claim.status === "APPROVED").reduce((total, claim) => total + claim.amount_irr, 0),
    pending: claims.filter(claim => claim.status === "PENDING").reduce((total, claim) => total + claim.amount_irr, 0),
  });
  if (mode === "worker") {
    const [task, claims] = await Promise.all([getAssignedTask(id, signal), claimsRequest]);
    const purchaseBudget = task.purchase_budget ?? 0;
    const totals = amounts(claims);
    const finished = task.status === "COMPLETED" || task.status === "CANCELLED";
    const labor = task.status === "COMPLETED" ? await ledgerAmount(id, "TASK_EARNINGS", signal).catch(() => null) : task.net_worker_amount;
    return {
      task_title: task.title, task_status: task.status, employer_name: task.employer_name, executor_name: "",
      started_at: task.started_at, counterparty_avatar: task.employer_avatar_url ?? null, executor_profile_id: null,
      counterparty_rating: task.employer_rating, counterparty_completed: task.employer_completed_tasks,
      counterparty_verified: task.employer_verified, counterparty_profile: task.employer_profile_url,
      conversation_url: task.conversation_url,
      currency_code: task.currency, agreed_wage: task.wage, purchase_budget: purchaseBudget, ...totals,
      held: finished ? 0 : task.secured_amount === null ? null : Math.max(0, task.secured_amount - totals.reimbursed),
      worker_net_wage: labor, unused_purchase_budget: Math.max(0, purchaseBudget - totals.reimbursed),
      employer_refund: task.status === "COMPLETED" && labor !== null ? Math.max(0, purchaseBudget - totals.reimbursed) : null,
    };
  }

  const [tasks, bids, executor, profile, claims] = await Promise.all([
    getEmployerTasks(), getTaskBids(id), getAssignedExecutor(id, signal).catch(() => null),
    getMyProfile().catch(() => null), claimsRequest,
  ]);
  const task = tasks.find(candidate => candidate.task_id === id);
  const bid = bids.find(candidate => candidate.task_id === id && candidate.status === "ACCEPTED");
  if (!task || !bid) throw new Error("تسک یا پیشنهاد پذیرفته‌شده پیدا نشد.");
  const status = executor?.task_status ?? task.status;
  const finished = status === "COMPLETED" || status === "CANCELLED";
  const purchaseBudget = task.item_cost_cap_amount ?? 0;
  const totals = amounts(claims);
  const [reserved, labor, refund] = await Promise.all([
    finished ? null : ledgerAmount(id, "ESCROW_RESERVATION", signal).catch(() => null),
    status === "COMPLETED" ? ledgerAmount(id, "ESCROW_RELEASE", signal).catch(() => null) : null,
    status === "COMPLETED" ? ledgerAmount(id, "ESCROW_REFUND", signal).catch(() => null) : null,
  ]);
  return {
    task_title: task.title, task_status: status, employer_name: profile?.full_name ?? "",
    executor_name: executor?.full_name || bid.executor_name, started_at: null,
    counterparty_avatar: executor?.avatar_url ?? null, executor_profile_id: bid.executor_profile_id,
    counterparty_rating: executor?.average_rating, counterparty_completed: executor?.completed_tasks_count,
    counterparty_verified: (executor?.verification_status ?? bid.executor_verification_status) === "APPROVED",
    counterparty_profile: `/worker/${encodeURIComponent(bid.executor_profile_id)}`,
    currency_code: task.currency_code ?? bid.task_currency_code ?? "IRR",
    agreed_wage: bid.proposed_wage_amount, purchase_budget: purchaseBudget, ...totals,
    held: finished ? 0 : reserved === null ? null : Math.max(0, reserved - totals.reimbursed),
    worker_net_wage: labor, unused_purchase_budget: Math.max(0, purchaseBudget - totals.reimbursed),
    employer_refund: refund,
  };
}

export function getEmployerDelivery(id: string, signal?: AbortSignal) {
  return apiRequest<Delivery>(`${employerPath(id)}/delivery/`, { signal });
}

export function approveDelivery(id: string) {
  return apiRequest<{ task_status: string; worker_labor_paid: number; unused_expenses_refunded: number }>(`${employerPath(id)}/approve-delivery/`, {
    method: "POST",
    headers: { "Idempotency-Key": `delivery-approval-${id}` },
  });
}

export function getTaskDisputes(id: string, signal?: AbortSignal) {
  return apiRequest<Dispute[]>(`${taskPath(id)}/disputes/`, { signal });
}

export function getDispute(id: string, disputeId: string, signal?: AbortSignal) {
  return apiRequest<Dispute>(`${taskPath(id)}/disputes/${encodeURIComponent(disputeId)}/`, { signal });
}

export function createDispute(id: string, fields: {subject: string; reason_code: string; description: string}, files: File[]) {
  const body = new FormData();
  for (const [field, value] of Object.entries(fields)) body.append(field, value);
  for (const file of files) body.append("evidence", file);
  return apiRequest<Dispute>(`${taskPath(id)}/disputes/`, { method: "POST", body });
}

export function getDisputeFile(id: string, disputeId: string, evidenceId: string, signal: AbortSignal) {
  return apiBlob(`${taskPath(id)}/disputes/${encodeURIComponent(disputeId)}/evidence/${encodeURIComponent(evidenceId)}/`, { signal });
}

export function disputeHref(id: string, disputeId: string) {
  return `/tasks/${encodeURIComponent(id)}/disputes/${encodeURIComponent(disputeId)}`;
}
