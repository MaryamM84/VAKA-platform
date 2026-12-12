# VAKA — System Architecture

## Scope and evidence

This document combines the observed November 2026 VAKA backend/frontend snapshots with the T3-02 FS-aligned Task Lifecycle State Pattern implementation. For lifecycle rules, the authoritative source is **FS Software, Section 7.2 (Task State Machine, pages 10–11)**, supplemented by Sections 5, 6.5, 7.3 and 7.4. The ERD is a **secondary design reference**, not the source of permitted transitions.

The earlier T3-02 design is retained below; Sprint 4 source at `e5c4b58` integrates internal wallet, escrow ledger and dispute persistence. See the Sprint 4 section and historical CI evidence; verify live deployment separately.

## System overview

```mermaid
flowchart LR
    U[Employer / Executor browser] --> F[Next.js + TypeScript frontend]
    F -->|REST / JSON over HTTP| API[Django REST Framework API]
    API --> AUTH[Accounts / JWT / permissions]
    API --> TASKS[Tasks / catalog / discovery]
    API --> BIDS[Offers / bidding]
    API --> DB[(PostgreSQL with PostGIS functionality)]
    AUTH --> DB
    TASKS --> DB
    BIDS --> DB
```

The frontend uses the Next.js App Router (`frontend/src/app/`) and calls the backend with `NEXT_PUBLIC_API_BASE_URL`. The backend provides REST endpoints, Django models and migrations, JWT-based authentication, and Swagger/OpenAPI documentation through drf-spectacular.

## Backend applications

| App | Present implementation / observed scope |
| --- | --- |
| `accounts` | User, roles, OTP/password authentication, executor profile, worker skills, preferences, service area, availability, verification |
| `tasks` | Task/category data, CRUD and discovery, plus FS-based GoF State Pattern in `tasks/lifecycle/` (`states.py`, `engine.py`, `errors.py`) |
| `offers` | Bid submission/update/withdrawal, employer decisions, and bid history; selection moves Task to `FUNDING_PENDING` before verified funding |
| `execution` | Guarded execution start, executor workspace, persisted progress/delivery and employer monitoring |
| `payments` | Escrow lifecycle, persisted wallet/ledger, expense reimbursement, employer approval and arbitration settlement |
| `reviews` | Persisted dispute lifecycle, party and ARBITER APIs, private evidence and audit history |
| `discovery`, `notifications` | Application scaffolds; actual task-discovery API is implemented in `tasks/views.py` in the inspected snapshot |

The later OpenAPI file also includes worker-neighborhood and worker-statistics endpoints. This may be ahead of the earlier backend ZIP, so confirm the target branch before release.

## Authentication and authorization

- Login is available via password or OTP, with JWT access/refresh endpoints.
- Protected APIs expect `Authorization: Bearer <access_token>`; missing/invalid credentials produce `401`.
- Role and verification checks may produce `403` after authentication.
- The observed backend REST authentication configuration includes JWT and session authentication; Basic authentication is not enabled in the inspected settings.
- `EMPLOYER` authorization governs task creation/publication. An approved, active executor is required for executor-specific discovery/bidding behavior.
- Worker identity verification is distinct from basic phone verification; worker verification status does not imply employer identity-verification support.

## Task lifecycle and data flow

```mermaid
flowchart TD
    A[Employer creates task] --> B[DRAFT + initial history]
    B -->|publish| C[OPEN + published_at]
    C --> D{Discovery eligibility}
    D -->|Eligible| E[Listed in discovery]
    D -->|Expired / filtered out| X[Not listed]
    E --> F[Approved executor submits bid]
    F --> G[Employer selects bid]
    G --> H[FUNDING_PENDING]
    H -->|Verified escrow HELD| I[ASSIGNED]
    H -->|Verified funding failure| C
    I --> J[IN_PROGRESS]
    J --> K[SUBMITTED]
    K --> L[APPROVED or DISPUTED]
```

Task creation records a `DRAFT` and its initial history entry, and publishing follows the server-controlled `DRAFT -> OPEN` transition. Publication does **not** require administrator approval. The task lifecycle engine uses a locked database transaction and records each transition in `TaskStatusHistory`. Discovery is a separate GET request; publishing a task does not invoke discovery automatically.

Publication validation covers required text, active category, estimated duration of 1–300 minutes, non-negative wage values, execution-window ordering and proposal deadline. Discovery additionally filters out non-`OPEN` or expired tasks. Client applications must not set `Task.status` directly.


## T3-02 — Task Lifecycle State Design Pattern (FS Section 7.2)

**Source of truth:** FS Software, Section 7.2, pages 10–11. The GoF **State Pattern** isolates allowed outgoing edges in a concrete state class for each of the 12 `TaskStatus` values. The engine validates the state edge **and** the business event, actor, financial/dispute evidence and timing conditions.

### Diagrams (tracked under `docs/src/`)

![Task lifecycle state machine — FS Section 7.2](src/mermaid-diagram.png)

[Open task lifecycle diagram](src/mermaid-diagram.png)

![Tasks, Bids & Cancellation ERD](src/erd/03%20-%20Tasks%2C%20Bids%20%26%20Cancellation.svg)

[Open Tasks, Bids & Cancellation ERD](src/erd/03%20-%20Tasks%2C%20Bids%20%26%20Cancellation.svg)

The SVG above is the visual reference. The authoritative transition list below is derived from FS Section 7.2. Keep the SVG synchronized with that list.

### Allowed task transitions

| Source state | Allowed target states |
| --- | --- |
| `DRAFT` | `OPEN`, `CANCELLED` |
| `OPEN` | `FUNDING_PENDING`, `CANCELLED`, `EXPIRED` |
| `FUNDING_PENDING` | `ASSIGNED`, `OPEN` |
| `ASSIGNED` | `IN_PROGRESS`, `CANCELLATION_REVIEW` |
| `IN_PROGRESS` | `SUBMITTED`, `CANCELLATION_REVIEW` |
| `SUBMITTED` | `APPROVED`, `DISPUTED` |
| `APPROVED` | `COMPLETED` (only after verified settlement) |
| `DISPUTED` | `COMPLETED`, `CANCELLED` (only after a recorded financial ruling) |
| `CANCELLATION_REVIEW` | `CANCELLED`, `DISPUTED` |
| `COMPLETED`, `CANCELLED`, `EXPIRED` | Terminal; no outgoing transitions |

This is **18 directed state-to-state edges** across **12 Task states**. New-task initialization is not counted as an edge. The engine rejects all other source/target combinations (for example, `OPEN -> ASSIGNED`, `ASSIGNED -> COMPLETED`, or reopening `CANCELLED`).

### Class and service responsibilities

```mermaid
classDiagram
    class TaskState {
        <<abstract>>
        +code
        +allowed_targets()
        +validate(target)
    }
    class DraftState
    class OpenState
    class FundingPendingState
    class AssignedState
    class InProgressState
    class SubmittedState
    class ApprovedState
    class DisputedState
    class CancellationReviewState
    class CompletedState
    class CancelledState
    class ExpiredState
    TaskState <|-- DraftState
    TaskState <|-- OpenState
    TaskState <|-- FundingPendingState
    TaskState <|-- AssignedState
    TaskState <|-- InProgressState
    TaskState <|-- SubmittedState
    TaskState <|-- ApprovedState
    TaskState <|-- DisputedState
    TaskState <|-- CancellationReviewState
    TaskState <|-- CompletedState
    TaskState <|-- CancelledState
    TaskState <|-- ExpiredState
```

- `backend/tasks/lifecycle/states.py`: abstract `TaskState`, 12 concrete state classes and the allowed-state map (`state_for`).
- `backend/tasks/lifecycle/engine.py`: checks source/target and event guards, ownership/role and financial evidence; persists `Task.status`, increments `Task.version`, and appends `TaskStatusHistory` in a transaction.
- `backend/tasks/lifecycle/errors.py`: standardized `TaskTransitionConflict` (`409 Conflict`) for invalid domain transitions. Authorization failures are separate (`403`).
- `backend/tasks/services.py`, `backend/tasks/task_management.py`, and `backend/offers/employer_bid_decisions.py`: should call the engine rather than modifying `Task.status` directly. Lock the task before related bids to avoid inconsistent concurrent updates.

### Financial and dispute boundaries (FS Sections 7.2–7.4)

Task state, escrow state and dispute-case state are **independent domains**:

- **Task:** `tasks/lifecycle/` owns the 12 states in the table above.
- **Escrow policy:** `payments/lifecycle.py` defines `INITIATED -> HELD` or `FAILED`, and `HELD -> DISPUTED`, `RELEASED`, `REFUNDED` or `PARTIALLY_SETTLED`; disputed holds may reach the three terminal settlement states. The payment services persist escrow/ledger changes.
- **Dispute-case policy:** `reviews/dispute_lifecycle.py` defines the stages (`OPEN`, `UNDER_REVIEW`, `DECIDED`, `CLOSED`) exposed by the Sprint 4 dispute API.

The flow `OPEN -> FUNDING_PENDING -> ASSIGNED` must not skip verified escrow funding. Likewise, `APPROVED -> COMPLETED` requires verified settlement; dispute outcomes require a recorded decision and financial evidence. A public API caller must not assert a financial confirmation. A task-state update does **not** itself release, reserve or refund money.

**Implementation limit:** T3-02 established the policy boundaries; Sprint 4 adds internal financial settlement and dispute persistence. External payout and automatic timeout release are not established by this implementation.

### Tests and traceability

- `backend/tests/test_task_lifecycle_fs.py` checks the 12-state / 18-edge graph and representative event/authorization/finance guards. The transition-matrix test covers 144 source/target combinations (18 allowed, 126 rejected).
- Existing task/offer/discovery regression suites should remain part of CI after the refactor.
- The historical main CI run at `e5c4b58` passed 634 tests; see [test report](evidence/sprint-4/test-report.md).
- For schema relationships and ERD evidence see [DATABASE.md](DATABASE.md).

## Geospatial behavior

- Task locations can have multiple ordered stops (`stop_order`).
- The backend stores exact and approximate coordinates using PostgreSQL/PostGIS geography functions.
- Discovery supports city/region and radius filters; `latitude`, `longitude`, and `radius_meters` must be supplied together for geospatial filtering.
- A worker's service-area settings store city, region, center coordinates and radius in kilometres.
- The later coverage feature stores selected neighborhood **names** and a `covers_entire_city` flag; it does not infer neighborhood polygons or automatically apply those preferences as task-matching constraints.

## Proposed future design (not shipped in the reviewed backend snapshot)

The supplied ERD includes assignment, escrow/ledger, dispute, reviews, recommendations and events. Sprint 4 implements internal financial and dispute records; other ERD entities and external integrations must still be verified individually. Treat unimplemented ERD entities as proposed until matching Django models, migrations, services and tests are available.

## Important source locations

- `backend/config/settings.py`, `backend/config/urls.py`
- `backend/accounts/models.py`, `backend/accounts/profile_urls.py`
- `backend/tasks/models.py`, `backend/tasks/services.py`, `backend/tasks/views.py`
- `backend/tasks/lifecycle/states.py`, `engine.py`, `errors.py`
- `backend/offers/models.py`, `backend/offers/views.py`, `backend/offers/employer_bid_decisions.py`
- `backend/payments/lifecycle.py`, `backend/reviews/dispute_lifecycle.py`, `backend/payments/settlement.py`, `backend/payments/strategies.py`, `backend/reviews/services.py`
- `backend/tests/test_task_lifecycle_fs.py`
- `frontend/src/app/`, `frontend/src/lib/`
- Diagrams in this repository: `docs/src/mermaid-diagram.png` and `docs/src/erd/`
- Supplied archive reference: `architecture/Technology-Stack.md` and `architecture/erd/`

## Sprint 4 — Execution and settlement architecture

The active backend routes execution and employer monitoring through `execution/`, financial operations through `payments/`, and dispute APIs through `reviews/`. The task State Pattern remains responsible for task transitions; settlement uses a distinct Strategy Pattern for allocation policy. Both use server-owned data and do not expose a public state setter.

```mermaid
flowchart TD
    E[Assigned verified executor] --> X[Execution workspace services]
    X --> T[Task lifecycle engine]
    M[Owning employer] --> P[Employer approval / settlement]
    Q[Task party] --> D[Dispute services]
    R[ARBITER] --> S[resolve_dispute]
    D --> T
    S --> K[SettlementStrategy]
    K --> F[FullRelease / FullRefund / PartialSettlement]
    S --> W[Wallet, ledger, escrow, immutable settlement]
    P --> W
    W --> T
    T --> H[TaskStatusHistory]
    D --> J[DisputeStatusHistory / evidence]
    S --> J
```

- `execution/workspace_services.py`: row-locked progress and delivery, accepted bid and verified active executor checks; delivery evidence is persisted before the task changes to `SUBMITTED`.
- `payments/settlement.py`: normal employer approval and dispute settlement own transaction, reconciliation, idempotency, ledger and state transitions. `payments/strategies.py` calculates the arbitration allocation without performing I/O.
- `reviews/services.py`: participant visibility, private evidence and review/close guards. `reviews/dispute_lifecycle.py` and `payments/lifecycle.py` represent separate state domains; their outcomes are persisted by services.
- Financial lock order: Task, Dispute (when applicable), accepted Bid, EscrowReservation, then Wallets ordered by ID. Dispute ruling requires `UNDER_REVIEW` and a verified `DISPUTED` hold; normal approval requires `HELD`.
- Task `IN_PROGRESS → SUBMITTED → APPROVED → COMPLETED` is the normal path; opening a dispute changes Task to `DISPUTED` and escrow to `DISPUTED`. A full refund ends in `CANCELLED`; full release and partial settlement end in `COMPLETED`. The dispute remains `DECIDED` until closed.
- Scope is internal wallet accounting; automated timeout payout and external bank/payment-gateway payout are not implemented by PR #97. No staging deployment or frontend arbitration UI is asserted by this source review.

See [strategy-pattern.md](strategy-pattern.md), [staging-deployment.md](staging-deployment.md), and [Sprint 4 technical evidence](evidence/sprint-4/README.md).

## Update policy

Update this document whenever component ownership, auth behavior, task state transitions, or service boundaries change. Verify changes against source code and generated OpenAPI, then review the relevant ERD as a separate design artifact.
