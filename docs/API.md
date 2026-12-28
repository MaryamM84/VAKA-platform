# VAKA — API Reference and Integration Guide

## Source of truth

This document is a human-readable entry point, not a replacement for the generated specification. Generate the live contract from the backend and compare it with the checked-in OpenAPI export before releasing changes.

- Development Swagger UI: `http://127.0.0.1:8000/api/docs/`
- Machine-readable schema: `http://127.0.0.1:8000/api/schema/`
- ReDoc: `http://127.0.0.1:8000/api/redoc/`
- Health endpoint: `GET /api/health/`

The Sprint 4 baseline is `main` at `e5c4b58` (10 December 2026). The checked-in export is `backend/VAKA Platform API.yaml`; regenerate it from the final source before release.

## Authentication

Protected endpoints accept JWT Bearer tokens:

```http
Authorization: Bearer <access_token>
```

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/auth/register/` | Register and initiate phone verification |
| POST | `/api/auth/register/verify-otp/` | Verify registration OTP |
| POST | `/api/auth/login/password/` | Log in using phone and password |
| POST | `/api/auth/login/otp/send/` | Request login OTP |
| POST | `/api/auth/login/otp/verify/` | Log in with OTP |
| POST | `/api/auth/otp/resend/` | Resend OTP |
| POST | `/api/auth/token/refresh/` | Refresh access token |
| POST | `/api/auth/token/verify/` | Check token validity |

In the inspected settings, access tokens live 15 minutes. A `401` means credentials are missing or invalid/expired; a `403` generally indicates the authenticated account lacks the necessary permission or state.

## Task catalog and task lifecycle

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/task-categories/` | List active task categories |
| GET | `/api/task-categories/{category_id}/subcategories/` | List direct subcategories |
| GET | `/api/skills/` | List active catalog skills; optional `category_id` |
| GET | `/api/tasks/` | List the authenticated employer's own tasks |
| POST | `/api/tasks/` | Create an employer-owned `DRAFT` task |
| POST | `/api/tasks/{task_id}/publish/` | Validate and publish a draft to `OPEN` |
| GET | `/api/discovery/tasks/` | Paginated list of discoverable eligible tasks |
| GET | `/api/discovery/tasks/{task_id}/` | Discoverable task detail |
| GET | `/api/task-categories/{category_id}/tasks/` | Discoverable tasks directly under a category |

Example draft creation (illustrative; use a **real** active category UUID and future UTC timestamps):

```json
{
  "category_id": "<existing-active-category-uuid>",
  "title": "خرید و تحویل دسته گل",
  "description": "خرید یک دسته گل تازه و تحویل در تهران",
  "estimated_duration_minutes": 60,
  "wage_budget_amount": 350000,
  "item_cost_cap_amount": 2000000,
  "receipt_required": true,
  "execution_window_start_at": "2026-11-16T12:00:00Z",
  "execution_window_end_at": "2026-11-16T14:00:00Z",
  "deadline_at": "2026-11-16T14:00:00Z",
  "proposal_deadline_at": "2026-11-16T10:00:00Z",
  "delivery_criteria": "تحویل سالم همراه رسید",
  "required_skills": [],
  "locations": [{
    "location_type": "SERVICE",
    "stop_order": 1,
    "city": "Tehran",
    "region": "Vanak",
    "latitude": 35.7587,
    "longitude": 51.4113
  }]
}
```

The timestamps above illustrate **a historical test case**, not necessarily valid future dates when reading this document. Replace them with future values when testing.

After creation, use the returned `task_id` for publishing. An `OPEN` status means publication succeeded, but does not guarantee inclusion in discovery: expiration, publication and other visibility checks still apply. Public discovery ignores browser JWTs; bid authorization is separate.

Discovery supports `category_id`, `city`, `region`, `latitude`, `longitude`, `radius_meters`, title/description/search, wage bounds, ordering, pagination, and page size. The radius is in **meters** here, unlike worker-profile `service_area_radius_km`.

## Bidding

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET / POST | `/api/offers/bids/` | List own submitted bids / submit a bid |
| GET / PATCH | `/api/offers/bids/{bid_id}/` | Read/update an owned bid |
| GET | `/api/offers/employer/bids/` | Employer's received bids |
| GET | `/api/offers/employer/bids/{bid_id}/` | Employer's bid detail |
| GET | `/api/offers/employer/tasks/{task_id}/bids/` | Bids on a particular owned task |

A bid must be from an eligible executor. The backend enforces one bid per executor per task and at most one accepted bid per task via database constraints.

## Current user's profile and worker setup

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET / PATCH | `/api/profile/me/` | Current user's profile |
| GET / POST | `/api/profile/me/skills/` | List/add worker skills |
| PATCH / DELETE | `/api/profile/me/skills/{worker_skill_id}/` | Update/delete worker skill |
| GET / PATCH | `/api/profile/me/preferences/` | Worker preferences |
| GET / PATCH | `/api/profile/me/service-area/` | City, region, map center, radius, citywide toggle |
| GET / POST | `/api/profile/me/service-area/neighborhoods/` | List/add selected neighborhood names |
| DELETE | `/api/profile/me/service-area/neighborhoods/{neighborhood_id}/` | Remove a saved neighborhood |
| GET / POST / PATCH | `/api/profile/me/availability/` | Read/add slots or update timezone |
| PATCH / DELETE | `/api/profile/me/availability/{availability_id}/` | Update/remove slot |
| GET | `/api/profile/me/statistics/` | Worker dashboard metrics |
| GET | `/api/profile/me/verification/` | Worker verification status |
| POST | `/api/profile/me/verification/documents/` | Upload verification document |
| POST | `/api/profile/me/verification/submit/` | Submit verification application |

### Worker coverage request examples

```http
PATCH /api/profile/me/service-area/
Content-Type: application/json
```

```json
{"service_area_city": "Tehran", "covers_entire_city": true}
```

```http
POST /api/profile/me/service-area/neighborhoods/
Content-Type: application/json
```

```json
{"name": "Vanak"}
```

Neighborhood names are selected by the client and stored as text. No authoritative city/neighborhood catalog or polygon validation is implied. Changing the stored city clears the previously selected neighborhoods; toggling whole-city coverage preserves them.

### Worker statistics response shape

```json
{
  "average_rating": null,
  "completed_tasks_count": 0,
  "received_offers_count": null,
  "submitted_bids_count": 0,
  "profile_completion_percent": 13
}
```

These are **example values**, not fixed outputs. `average_rating` and `received_offers_count` currently have no implemented source of truth and may return `null`. Completed tasks are provisionally counted from accepted bids on completed tasks; profile completion is an initial eight-check formula, not a finalized business policy.

## Administration

Admin worker-verification review routes live under `/api/admin/worker-verifications/` and support listing, retrieving, approving, rejecting and controlled document downloads. They concern **worker** verification, not admin approval of employer-created task publication.

Category management is exposed under `/api/manage/task-categories/` with permissions documented in the live schema.

## Errors and client integration

- `200` successful read/action; `201` created; `204` deleted with no response body.
- `400` invalid input; `401` absent/invalid authentication; `403` forbidden; `404` missing/not accessible; `409` conflicting task publication state.
- Client should display API validation errors rather than assume creation or publication succeeded.
- Keep access tokens out of logs, Git commits, issue trackers and screenshots.
- Use the generated OpenAPI spec for exact request/response fields and security requirements.

## Expense claims and receipt reimbursement (MVP)

## Business flow

The accepted, verified executor uploads one to three JPEG/PNG/WebP receipt images
and the **requested amount in IRR**, during `ASSIGNED` or `IN_PROGRESS`.
The employer reviews the pending claim and either rejects with a reason, or
approves it. Approval moves the exact amount **from the employer's reserved
wallet balance to the executor's available wallet balance** in a single DB
transaction. An approved claim is idempotent; a second approval is a read-only
replay. Expense payments do not alter task status, release labor compensation,
or charge commission on materials.

This is **internal, simulated VAKA credit** until a real gateway/payment
settlement integration exists. It does NOT transfer money to a bank account,
verify that the receipt reflects a real purchase, or solve funding for workers
who do not have enough cash to buy goods up front.

## API

All endpoints require authentication:

| Method | Path | Access |
| --- | --- | --- |
| POST | `/api/tasks/{task_id}/expense-claims/` | Assigned verified executor |
| GET | `/api/tasks/{task_id}/expense-claims/?page=1&page_size=10` | Employer, accepted executor, or ARBITER for disputed task |
| POST | `/api/tasks/{task_id}/expense-claims/{claim_id}/approve/` | Task employer |
| POST | `/api/tasks/{task_id}/expense-claims/{claim_id}/reject/` | Task employer |
| GET | `/api/tasks/{task_id}/expense-claims/{claim_id}/receipts/{receipt_id}/` | Employer, accepted executor, or ARBITER for disputed task |

Create uses `multipart/form-data`: `amount_irr` integer, `description` string,
`receipts` repeated file field (1-3 files). Supports JPEG/PNG/WebP, <=5 MiB and
<=16 megapixels each. Receipt images live in `PRIVATE_MEDIA_ROOT`, not
`MEDIA_ROOT` or a public URL. Responses contain authenticated image-view URLs.
Reject uses JSON: `{ "reason": "Unreadable invoice" }`. Approve takes no body.
Read responses show `status` (`PENDING`, `APPROVED`, `REJECTED`), `amount_irr`,
review timestamp, rejection reason, and attached receipts.

Example: 1,700,000 **toman** must be sent as **17,000,000 IRR**.
The employer's available balance was reduced when the escrow hold was placed.
Approval debits the reserved balance, not the available balance again.

## Important constraints and tests

- Claims are bound to one accepted bid, escrow and task.
- Pending claims plus approved claims cannot exceed the expense cap at submission.
- Approval checks approved total against the expense cap inside a transaction.
- The task row and escrow are locked to serialize competing approvals.
- The employer debit and worker credit each have immutable ledger entries;
  paired references are stored on the approved claim.
- The existing HELD escrow remains valid after partial expense payout;
  remaining held amount becomes `reservation.amount - approved expenses` (reservation includes any snapshotted employer fee).
- Rejected claims can be resubmitted as new claims; no transfer happens on rejection.
- Once a claim is approved, its images, amount, and status are not editable via API.
- Final labor settlement/refunds implemented after this feature read already reimbursed expense claims to avoid double reimbursement. See Sprint 4 below.

## Run tests

From `backend/`, after activating your normal venv and database:

```powershell
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py test tests.test_expense_claims tests.test_wallet_api tests.test_executor_workspace --keepdb
python manage.py test tests --keepdb
```

Use a dedicated task branch, review the PR and merge into main only after checks.

## Sprint 4 — Execution, delivery, dispute and settlement

See [Delivery, Receipt, Dispute and Settlement API](dispute-settlement-api.md) for the full endpoint table and decision payloads. The checked-in schema is generated from `backend/` with `python manage.py spectacular --file "VAKA Platform API.yaml" --validate`. The live Swagger UI includes synthetic request/response examples; the examples are not production records.

| Method | Endpoint | Actor | Success |
| --- | --- | --- | --- |
| POST | `/api/tasks/{task_id}/start/` | Assigned, approved executor | 200, `IN_PROGRESS` |
| GET / POST | `/api/executor/tasks/{task_id}/progress-reports/` | Assigned executor | 200 paginated / 201 |
| GET | `/api/employer/tasks/{task_id}/progress-reports/` | Owning employer | 200 paginated |
| GET / POST | `/api/executor/tasks/{task_id}/delivery/` | Assigned executor | 200 / 201, `SUBMITTED` on POST |
| GET | `/api/employer/tasks/{task_id}/delivery/` | Owning employer | 200 |
| POST | `/api/employer/tasks/{task_id}/approve-delivery/` | Owning employer | 200, `COMPLETED` |
| GET / POST | `/api/tasks/{task_id}/expense-claims/` | Task parties or ARBITER for disputed task / assigned executor for POST | 200 paginated / 201 |
| POST | `/api/tasks/{task_id}/expense-claims/{claim_id}/approve/` | Employer | 200 |
| POST | `/api/tasks/{task_id}/expense-claims/{claim_id}/reject/` | Employer | 200 |
| GET | `/api/tasks/{task_id}/expense-claims/{claim_id}/receipts/{receipt_id}/` | Task parties or ARBITER for disputed task | 200 binary image |
| GET | `/api/disputes/mine/` | Active task participant | 200 paginated with summary |
| GET / POST | `/api/tasks/{task_id}/disputes/` | Task parties / ARBITER for GET | 200 array / 201 |
| GET | `/api/tasks/{task_id}/disputes/{dispute_id}/` | Task parties / ARBITER | 200 |
| POST | `/api/tasks/{task_id}/disputes/{dispute_id}/evidence/` | Task parties | 201 array |
| GET | `/api/tasks/{task_id}/disputes/{dispute_id}/evidence/{evidence_id}/` | Task parties / ARBITER | 200 binary file |
| GET | `/api/arbiter/disputes/` | ARBITER | 200 paginated with summary |
| GET | `/api/arbiter/disputes/{dispute_id}/` | ARBITER | 200 |
| POST | `/api/arbiter/disputes/{dispute_id}/start-review/` | ARBITER | 200, `UNDER_REVIEW` |
| POST | `/api/arbiter/disputes/{dispute_id}/decision/` | ARBITER | 200, `DECIDED` |
| POST | `/api/arbiter/disputes/{dispute_id}/close/` | ARBITER | 200, `CLOSED` |

All require JWT authentication for normal API clients. Send a unique `Idempotency-Key` header for delivery approval, expense approval and dispute decision; retry the same operation with the same key and payload. Start, delivery approval, start-review and close take no request body; expense approval needs no body. Do not send client-calculated escrow status or a client-selected task state. All amounts are integer IRR. See [Strategy Pattern](ARCHITECTURE.md#strategy) for arbitration allocation and [Business Rules](BUSINESS_RULES.md) for state and authorization guards.

The global error response is `{"error":{"code":"...","message":"...","details":[]}}`; validation may include field-level details. A 409 signals a conflict with state or financial/idempotency guards. File downloads return binary bytes, not JSON. Use multipart/form-data with actual file parts for receipt/evidence uploads; a filename in an example is illustrative only.
