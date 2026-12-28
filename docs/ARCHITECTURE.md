# VAKA — Software architecture and design patterns

## System overview

VAKA uses a **modular monolith** for its business logic. One Django project registers eight domain apps, exposes them through one URL configuration and deploys them together behind Gunicorn. The apps communicate through Python calls and share one transactional database. This lets the platform record the selected executor, reserve funds and advance the task status in a single transaction. If any step fails, all three changes roll back. Next.js has a separate build and uses the API over HTTP. [System diagram](../README.md#architecture-and-repository-structure) · [Django settings](../backend/config/settings.py) · [Compose services](../docker-compose.yml)

### Domain responsibilities

| Module | Responsibility |
| --- | --- |
| `accounts` | Authentication, roles, profiles, skills, availability, service areas and identity verification |
| `tasks` | Task catalog, publication, discovery queries and lifecycle transitions with status history |
| `offers` | Bid submission, withdrawal and employer selection |
| `execution` | Executor workspace, progress reports, delivery and employer monitoring |
| `payments` | Wallets, escrow reservations, ledger entries, expenses and settlement |
| `reviews` | Dispute cases, private evidence, arbitration and post-task ratings |
| `discovery` | Public landing statistics and recommendations assembled from tasks, bids and profiles |
| `notifications` | In-app notifications, unread counts, read status and task reminders |
| `ai` | Python package called by task endpoints for recommendations, price suggestions and consistency checks |

### Calls within the backend

```mermaid
flowchart TD
    Discovery[discovery] -->|Public worker profiles| Accounts[accounts]
    Discovery -->|Task discovery queries| Tasks[tasks]
    Discovery -->|Bid data| Offers[offers]
    Offers -->|Advance task state| Tasks
    Offers -->|Reserve funds| Payments[payments]
    Execution[execution] -->|Record delivery| Tasks
    Execution -->|Notify participants| Notifications[notifications]
    Reviews[reviews] -->|Dispute escrow hold| Payments
    Reviews -->|Open dispute on task| Tasks
    Tasks -->|Rank eligible tasks| AI[ai]
```

Accepting a bid locks the task and moves it from `OPEN` to `FUNDING_PENDING`. The offer service calls the payment module to reserve funds and uses the verified hold to complete assignment. Because the modules share a transaction, the bid decision, task history, escrow and wallet ledger commit together. [Bid acceptance](../backend/offers/employer_bid_decisions.py) · [Payment service](../backend/payments/services.py)

### Technology choices

| Area | Technology | Reason it fits this design |
| --- | --- | --- |
| Web interface | Next.js App Router, React and TypeScript | File-based routes organize employer and executor screens. Typed API helpers give screens a common representation of requests and responses. |
| Business logic and API | Django, Django REST Framework and Gunicorn | Django groups models and migrations by domain. DRF handles serialization and permissions at the HTTP boundary. Gunicorn serves the shared WSGI application. |
| Authentication and API contract | Simple JWT and drf-spectacular | Access and refresh tokens support the separate web client. The generated OpenAPI schema exposes endpoint contracts for integration. |
| Persistence and location | PostgreSQL and PostGIS | Row locks and transactions coordinate task assignment with wallet movements. Spatial queries support nearby-task discovery using distances in metres. |
| Uploaded files | Django storage and filesystem directories | Separate public and private roots allow avatar delivery and permission-checked access to verification documents and evidence. |
| Recommendations | In-process Python services and provider adapters | Task endpoints reuse ranking logic locally and can opt into AvalAI model calls through configuration. |
| Deployment | Docker Compose | Separate frontend, backend and database services reproduce the application topology with a persistent database volume. |

See the [frontend dependencies](../frontend/package.json), [task API client](../frontend/src/lib/task-api.ts), [API routes](../backend/config/urls.py), [private storage](../backend/accounts/storage.py) and [AI adapters](../backend/ai/adapters/).

## Frontend architecture

The web application is a single Next.js App Router project. Routes under `src/app` organize navigation by workflow, including the marketplace, employer and worker workspaces, profiles and administration. The root layout sets Persian right-to-left rendering and mounts the header, footer, admin access context and notification provider across routes. [Routes](../frontend/src/app/) · [Root layout](../frontend/src/app/layout.tsx)

| Responsibility | Implementation and rationale |
| --- | --- |
| Rendering and interaction | Server Components can compose a page and export metadata, as on the home page. Interactive screens use React Client Components for browser events, effects and form state. Some route files implement this interaction directly, while others delegate it to feature components. |
| Components and state | Feature folders in `src/components` group workflows such as task creation and verification. The task wizard owns its step, form data and validation errors. React Context gives multiple screens access to the same notification feed. |
| HTTP integration | TypeScript modules in `src/lib` expose operations such as `createTask` and `publishEmployerTask`. Both use the task API helper to build requests against `NEXT_PUBLIC_API_BASE_URL`, attach the access token and handle API errors. Django checks permissions and persists task state. |
| Presentation | Global CSS loads Tailwind and the Vazirmatn font and defines shared colors. CSS Modules scope styles to individual screens and components. |

### Example flow — creating and publishing a task

```mermaid
flowchart TD
    Page["App Router page: /employer/tasks/create"] -->|Renders| Wizard["TaskCreationWizard · Client Component"]
    Wizard -->|Form data| Create["task-api.ts · createTask"]
    Create -->|POST /api/tasks/| API["Django REST API"]
    API -->|Created task ID via client| Wizard
    Wizard -->|Publish action and saved ID| Publish["employer-api.ts · publishEmployerTask"]
    Publish -->|POST to task publish endpoint| API
```

Saving a draft stops after creation. Publishing uses the returned task ID for a second request. If publication fails, the wizard displays the error and keeps the ID so a retry from the same mounted form reuses the draft. [Route](../frontend/src/app/employer/tasks/create/page.tsx) · [Wizard](../frontend/src/components/task-creation/TaskCreationWizard.tsx) · [Task client](../frontend/src/lib/task-api.ts) · [Employer client](../frontend/src/lib/employer-api.ts)

## Access, location and persistence

The API accepts JWTs and Django sessions. Password and OTP login support the web client. Employers own task publication. Executor operations check the active profile and verification status. Protected endpoints check the caller's role and relationship to the record before allowing an operation. [Authentication settings](../backend/config/settings.py) · [Task permissions](../backend/tasks/permissions.py)

A task can have several ordered stops. Discovery uses approximate coordinates for public results and supports distance filtering when latitude, longitude and radius are supplied together. A worker profile can record a service-area center, radius and selected neighborhoods. The database design documents the schema, spatial data and relationships. [Database design and current ERD](DATABASE.md)

## Execution and settlement

A verified executor submits delivery evidence before the task reaches `SUBMITTED`. The owning employer can approve delivery against a held reservation. Opening a dispute records a case and changes both the task and the hold to `DISPUTED`. Tasks and dispute cases each have a status history table. `EscrowReservation` stores the current hold status. Wallet transactions record how the funds move, and `EscrowSettlement` records the final allocation. [Financial models](../backend/payments/models.py) · [Execution services](../backend/execution/workspace_services.py) · [Dispute services](../backend/reviews/services.py)

```mermaid
flowchart TD
    Delivery["Submitted delivery"] -->|Employer approves| Approval["Settle held reservation"]
    Delivery -->|Participant opens case| Case["Dispute open and escrow disputed"]
    Case -->|Arbiter starts review| Review["Case under review"]
    Review -->|Arbiter rules| Decision["Calculate arbitration allocation"]
    Approval --> Wallet["Post wallet and ledger movements"]
    Decision --> Wallet
    Wallet --> Task["Record final task and escrow states"]
    Decision --> Decided["Case decided"]
    Decided -->|Close case| Closed["Case closed"]
```

## Design patterns

| Pattern | GoF category | Decision it owns |
| --- | --- | --- |
| [State](#state) | Behavioral | Which transitions are legal from the current task status? |
| [Strategy](#strategy) | Behavioral | How should the remaining escrow be split for this ruling? |
| [Adapter](#adapter) | Structural | How does an external model request become a domain-level advisory result? |

### State

**Problem and rationale.** Publication, bid acceptance, delivery and dispute handling can all change the same task. A transition permitted during delivery can be invalid during bidding. Giving each source state its allowed destinations lets every caller use the same rules. The lifecycle engine adds checks that depend on the event, actor, deadline and recorded evidence.

**Implementation.** `state_for(task.status)` selects a concrete `TaskState`. Its `validate(target)` checks the outgoing edge. On a locked task row inside a transaction, `transition_task_locked` validates the event, updates the status, increments the version and appends a `TaskStatusHistory` entry. The 12 task states allow the 18 transitions listed below. [State classes](../backend/tasks/lifecycle/states.py) · [Transition engine](../backend/tasks/lifecycle/engine.py)

| Current state | Permitted next states |
| --- | --- |
| `DRAFT` | `OPEN`, `CANCELLED` |
| `OPEN` | `FUNDING_PENDING`, `CANCELLED`, `EXPIRED` |
| `FUNDING_PENDING` | `ASSIGNED`, `OPEN` |
| `ASSIGNED` | `IN_PROGRESS`, `CANCELLATION_REVIEW` |
| `IN_PROGRESS` | `SUBMITTED`, `CANCELLATION_REVIEW` |
| `SUBMITTED` | `APPROVED`, `DISPUTED` |
| `APPROVED` | `COMPLETED` |
| `DISPUTED` | `COMPLETED`, `CANCELLED` |
| `CANCELLATION_REVIEW` | `CANCELLED`, `DISPUTED` |
| `COMPLETED`, `CANCELLED`, `EXPIRED` | Terminal |

**Example and verification.** Selecting a bid first moves the task to `FUNDING_PENDING`. Assignment requires a verified hold for that task. A failed funding event can return it to `OPEN`. The tests check the transition matrix, a successful assignment, rejected state skips and rejection of financial proof for another task. [Lifecycle tests](../backend/tests/test_task_lifecycle_fs.py)

### Strategy

**Problem and rationale.** An arbiter may award all remaining funds to the executor, refund the employer, or split the balance. All three decisions need the same locking, ledger and audit rules. Making just the allocation interchangeable lets each ruling use the same transaction and lets the split be tested independently of the database.

**Implementation.** `resolve_dispute` computes the remaining hold from the reservation minus previously approved expense claims. It calls `get_settlement_strategy(decision)` and delegates the arithmetic to `SettlementStrategy.calculate`. Each implementation returns an immutable `SettlementAllocation` whose release and refund add up to the server-calculated hold. Full strategies reject caller-supplied amounts. A partial ruling requires two positive integers. [Strategies](../backend/payments/strategies.py) · [Settlement service](../backend/payments/settlement.py)

**Example and verification.** For a remaining hold of 50,000,000 IRR, the following are alternative outcomes of a ruling.

| Strategy | Executor credit | Employer refund | Final escrow / task |
| --- | ---: | ---: | --- |
| `FullReleaseStrategy` | 50,000,000 | 0 | `RELEASED` / `COMPLETED` |
| `FullRefundStrategy` | 0 | 50,000,000 | `REFUNDED` / `CANCELLED` |
| `PartialSettlementStrategy` | 30,000,000 | 20,000,000 | `PARTIALLY_SETTLED` / `COMPLETED` |

An active arbiter rules on a case under review with a disputed hold. The service locks the task, dispute, accepted bid, reservation and wallets, ordering the wallets by ID. It records the internal wallet movements, settlement, state transitions and idempotency response together. The ledger distinguishes a debit from reserved funds (`ARBITRATION_RELEASE`), a credit to the executor (`ARBITRATION_AWARD`) and a return to the employer (`ARBITRATION_REFUND`). Each reservation has at most one immutable settlement. Arbitration credits the award directly to the executor with zero additional platform fee. Ordinary employer approval applies the fees recorded at reservation. Settlement tests cover all three rulings, an invalid split, replay of a completed ruling and reuse of a key with a different request. [Settlement tests](../backend/tests/test_dispute_settlement.py)

### Adapter

**Problem and rationale.** Checking whether a task description fits its title and estimated duration requires a domain answer, even when the provider times out or returns malformed data. A provider-neutral contract keeps SDK payloads and errors in one place. It also lets the same workflow run against a deterministic test double.

**Implementation.** `TaskConsistencyService` calls `AIAdapter.analyze_task` with the title, description and estimated minutes. `AvalAIAdapter` translates these fields into an OpenAI-compatible Responses API request and validates structured output. Its result contains two judgments, an optional suggested duration and a reason. `MockAIAdapter` implements the same contract. The factory selects the adapter using server-side configuration. [Contract](../backend/ai/adapters/base.py) · [AvalAI adapter](../backend/ai/adapters/avalai.py) · [Mock adapter](../backend/ai/adapters/mock.py) · [Factory](../backend/ai/adapters/factory.py)

```mermaid
flowchart LR
    Service["TaskConsistencyService"] -->|analyze_task| Contract["AIAdapter"]
    Contract --> Live["AvalAIAdapter"]
    Contract --> Mock["MockAIAdapter"]
    Live -->|Structured request| Provider["AvalAI Responses API"]
    Provider -->|Structured output| Live
```

| Provider setting | Behavior |
| --- | --- |
| `disabled` (default) | Preview reports that advice is unavailable without an external call. |
| `avalai` | The backend supplies the key, model and base URL. The SDK uses a configurable timeout (8 seconds by default), zero automatic retries and `store=False` for task analysis. |
| `mock` | Deterministic outcomes for development and testing. Factory selection requires debug mode. Tests can also inject the adapter directly. |

**Example and verification.** If the provider times out, the adapter translates the failure to `AIAdapterError`. The service returns `unavailable`. Preview leaves the task untouched. Create and publish run the advisory check after the domain write, so provider failure preserves the successful write, although the synchronous call can delay the response. A warning leaves the final decision with the user. Hard validation still enforces the 1–300 minute range. Tests cover provider response parsing, failure normalization and the create/publish paths. [Consistency service](../backend/ai/services/task_consistency.py) · [Adapter tests](../backend/tests/test_ai_avalai_adapter.py) · [Integration tests](../backend/tests/test_ai_task_integration.py) · [API contract](AI.md#task-consistency-response)
