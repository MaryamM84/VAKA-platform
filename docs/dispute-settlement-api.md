# Delivery, Receipt, Dispute and Settlement API

All endpoints are under `/api/` and require authentication unless stated otherwise. The active role codes are `EMPLOYER`, `EXECUTOR` and the seeded `ARBITER` role.

## Existing delivery and receipt endpoints

| Method | Path | Actor | Purpose |
|---|---|---|---|
| POST | `/api/executor/tasks/{task_id}/delivery/` | Assigned executor | Submit final summary and HTTPS evidence URLs |
| GET | `/api/executor/tasks/{task_id}/delivery/` | Assigned executor | Read submitted delivery |
| GET | `/api/employer/tasks/{task_id}/delivery/` | Employer | Read the assigned executor's delivery evidence |
| POST | `/api/employer/tasks/{task_id}/approve-delivery/` | Employer | Approve delivery and run standard settlement |
| GET/POST | `/api/tasks/{task_id}/expense-claims/` | Task parties | List or submit purchase reimbursement claims |
| POST | `/api/tasks/{task_id}/expense-claims/{claim_id}/approve/` | Employer | Approve a receipt claim and reimburse it |
| POST | `/api/tasks/{task_id}/expense-claims/{claim_id}/reject/` | Employer | Reject a receipt claim with a reason |
| GET | `/api/tasks/{task_id}/expense-claims/{claim_id}/receipts/{receipt_id}/` | Task parties / ARBITER for disputed task | Download a private receipt |

The receipt-claim approval and delivery-approval endpoints require an `Idempotency-Key` header. Receipt reimbursement remains separate from the service-wage settlement.

## Task-party dispute endpoints

| Method | Path | Actor | Purpose |
|---|---|---|---|
| GET | `/api/disputes/mine/?status=OPEN&search=...` | Authenticated employer or executor | List the current user's disputes with status/search filters and status counters |
| GET | `/api/tasks/{task_id}/disputes/` | Task parties / ARBITER | List the task's dispute |
| POST | `/api/tasks/{task_id}/disputes/` | Employer or assigned executor | Open a dispute and lock escrow |
| GET | `/api/tasks/{task_id}/disputes/{dispute_id}/` | Task parties / ARBITER | Read case details and evidence metadata |
| POST | `/api/tasks/{task_id}/disputes/{dispute_id}/evidence/` | Employer or assigned executor | Append private evidence while case is open/reviewing |
| GET | `/api/tasks/{task_id}/disputes/{dispute_id}/evidence/{evidence_id}/` | Task parties / ARBITER | Download private evidence |

Opening a dispute is permitted only after delivery submission and requires a verified `HELD` escrow. Pending purchase claims must be resolved before opening so no receipt reimbursement can move funds after the escrow is locked. The dispute detail response includes delivery evidence, purchase receipt claims and receipt download links for the employer, executor and ARBITER. It also exposes append-only `status_history` and, after a ruling, the immutable settlement plus its associated `ledger_entries`. The mine and ARBITER queue list endpoints return `summary.total`, `summary.open`, `summary.under_review`, `summary.decided` and `summary.closed` independently of the active list filter. The task-scoped dispute list returns an array without summary.

### Open dispute request

`POST /api/tasks/{task_id}/disputes/` (`application/json` or `multipart/form-data`)

```json
{
  "subject": "Delivery quality issue",
  "reason_code": "QUALITY",
  "description": "The delivered work does not meet the agreed quality criteria."
}
```

Allowed reason codes: `QUALITY`, `INCOMPLETE`, `LATE_DELIVERY`, `NOT_AS_DESCRIBED`, `COMMUNICATION`, `OTHER`.

For multipart requests, repeat the `evidence` field for up to five PDF, JPEG, PNG or WebP files (10 MB each). Evidence is stored privately and is not exposed as a public storage path.

## Referee endpoints

| Method | Path | Actor | Purpose |
|---|---|---|---|
| GET | `/api/arbiter/disputes/?status=OPEN&search=...` | ARBITER | List/filter referee queue with status counters |
| GET | `/api/arbiter/disputes/{dispute_id}/` | ARBITER | Read full case |
| POST | `/api/arbiter/disputes/{dispute_id}/start-review/` | ARBITER | `OPEN → UNDER_REVIEW` |
| POST | `/api/arbiter/disputes/{dispute_id}/decision/` | ARBITER | Record and execute financial ruling |
| POST | `/api/arbiter/disputes/{dispute_id}/close/` | ARBITER | `DECIDED → CLOSED` after settlement |

### Decision request

Every decision request requires a unique `Idempotency-Key` header.

Full release:

```json
{
  "decision": "FULL_RELEASE",
  "decision_reason": "The evidence confirms that the agreed work was delivered."
}
```

Full refund:

```json
{
  "decision": "FULL_REFUND",
  "decision_reason": "The evidence confirms that the required work was not delivered."
}
```

Partial settlement:

```json
{
  "decision": "PARTIAL_SETTLEMENT",
  "release_amount": 30000000,
  "refund_amount": 20000000,
  "decision_reason": "The evidence supports a partial award based on the completed work."
}
```

For partial settlement, the server verifies that both amounts are positive and that their sum equals the remaining held escrow after approved receipt reimbursements. Integer amounts follow the backend `IRR`/`amount_irr` convention. If the UI displays Toman, convert at the API boundary (1 Toman = 10 IRR); do not send the displayed Toman number unchanged.

## State and error handling

- `400`: invalid input, unsupported reason/decision, invalid evidence or missing Idempotency-Key.
- `403`: authenticated user lacks the required role.
- `404`: task/dispute/evidence is not visible to the requesting user.
- `409`: invalid state transition, missing verified escrow, pending purchase claim, amount mismatch or Idempotency-Key conflict.

Swagger/OpenAPI is generated from the DRF Spectacular schema at the existing `schema` route. Regenerate the checked-in YAML snapshot from the backend directory with:

```bash
python manage.py spectacular --file "VAKA Platform API.yaml" --validate
```

The API schema tests verify the new paths and the required decision header.

## Sprint 4 — Response examples and integration notes

The Swagger examples are synthetic; use actual UUIDs from your own test flow. For delivery submission, send:

```json
{"summary":"Completed the agreed delivery.","evidence_urls":["https://example.com/delivery.jpg"]}
```

A successful delivery returns HTTP 201:

```json
{"delivery_id":"00000000-0000-4000-8000-000000000002","task_id":"00000000-0000-4000-8000-000000000001","summary":"Completed the agreed delivery.","evidence_urls":["https://example.com/delivery.jpg"],"created_at":"2026-12-10T12:00:00Z","status":"SUBMITTED"}
```

Employer approval sends no body and uses `Idempotency-Key: <unique-key>`. The HTTP 200 response contains `task_id`, `reservation_id`, `task_status`, `escrow_status`, `currency_code`, `reserved_amount`, `worker_labor_paid`, `expenses_reimbursed`, `unused_expenses_refunded`, `employer_fee_amount`, `worker_fee_amount`, `total_platform_fee_amount`, `worker_total_received`, `employer_total_paid`. Example arithmetic (no purchase cap): 50,000,000 IRR labor + 5,000,000 employer fee = 55,000,000 reserved; 2,500,000 worker fee yields 47,500,000 net worker labor and 7,500,000 total fees. The current new-reservation policy is 10% employer and 5% worker labor-only commission (`payments/fees.py`); historical reservation snapshots remain unchanged.

A partial arbitration ruling returns HTTP 200 (separate scenario):

```json
{"dispute_id":"00000000-0000-4000-8000-000000000008","task_id":"00000000-0000-4000-8000-000000000001","status":"DECIDED","decision":"PARTIAL_SETTLEMENT","escrow_status":"PARTIALLY_SETTLED","held_amount":50000000,"release_amount":30000000,"refund_amount":20000000,"currency_code":"IRR","settlement_id":"00000000-0000-4000-8000-000000000010","decision_reason":"The evidence supports a partial award for completed work.","decided_at":"2026-12-10T12:30:00Z"}
```

Full release/refund return the same response shape with `RELEASED`/`REFUNDED` escrow status and zero for the opposite allocation. Dispute detail includes nullable settlement before a decision and full ledger entries after a decision. The mine and arbiter queues return `count`, `next`, `previous`, `results`, `summary`; the task-scoped list returns an array with no summary. Expense claims list is paginated (`count`, `next`, `previous`, `results`). Start-review and close require no body. Use multipart file uploads for evidence and receipts; private file downloads return the corresponding binary media type.

See live `/api/docs/` for full response objects and decision alternatives, and [Sprint 4 evidence](evidence/sprint-4/README.md) for verification status.
