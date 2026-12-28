# VAKA database design

VAKA stores marketplace records in PostgreSQL. A task connects the employer who requests work, the executor who bids for it, and the wallet that funds it. Separate rows record delivery, movement of funds, and any subsequent ruling. This lets the platform answer three different questions about the same job: what stage the work has reached, where the money went, and who authorized each change.

[Editable ERD (draw.io)](src/VAKA-Database-ERD.drawio) · [ERD (PDF)](src/VAKA-Database-ERD.drawio.pdf) · [Google Drive copy](https://drive.google.com/file/d/14qsCghAJ8203lQMS2m2jbB1KqoUrbf2F/view?usp=sharing)

## Schema scope and notation

The ERD covers **49 physical tables, 423 columns, and 78 foreign keys** in the verified local PostgreSQL `public` schema. It includes Django's implicit junction tables, framework tables, the recommendation cache, and the PostGIS spatial reference table. The relationship map links to domain pages, where each foreign-key line ends at the referenced table and column. Django migrations describe how to build the application schema. Service code supplies the transaction and authorization rules described below.

| ERD notation | How to read it |
| --- | --- |
| `PK`, `PK1`, `PK2` | Primary key. Numbers give the column order in a composite key. |
| `FK` and `UQ` | Foreign key and uniqueness. Composite and conditional uniqueness rules appear beneath the table. |
| `NN` and `NULL` | The column requires a value or permits SQL null, respectively. |
| Double bar, circle and bar, circle and crow's foot | Exactly one, zero or one, and zero or many related rows. For example, a delivery requires one task, while a task can exist before it has a delivery. |

Most domain entities use UUID primary keys. Some junction, framework, and operational tables use integer keys. Column labels use the physical PostgreSQL names, including `users.password_hash` and `users.last_login_at`. Monetary amounts use integer fields and currency codes use `char(3)`. Timestamps such as `created_at` use `timestamptz`. An identifier carried in a notification, audit payload, or external reference has referential integrity only when the ERD shows a foreign key.

## Relationships across domains

The accepted bid identifies the executor for a task. Its reservation connects that assignment to the employer's wallet. Starting at the reservation, a reviewer can follow the money to individual entries and the final settlement, or follow a disputed payment to the case and its evidence.

```mermaid
erDiagram
    users ||--o{ tasks : posts
    users ||--o| executor_profiles : owns
    users ||--o| wallets : owns
    tasks ||--o{ bids : receives
    executor_profiles ||--o{ bids : submits
    tasks ||--o| task_deliveries : receives
    bids ||--o{ escrow_reservations : funds
    wallets ||--o{ escrow_reservations : supplies
    escrow_reservations |o--o{ wallet_transactions : identifies
    escrow_reservations ||--o{ expense_claims : funds
    escrow_reservations ||--o| escrow_settlements : settles
    escrow_reservations ||--o| disputes : concerns
    disputes ||--o{ dispute_evidence : contains
```

## Accounts, roles, and executor coverage

| Tables | Purpose and relationships |
| --- | --- |
| `users`, `roles`, `user_roles` | A phone number identifies one account. The primary key of a role assignment is `(user_id, role_id)`. A separate nullable `assigned_by_user_id` identifies the account that granted the role. |
| `executor_profiles`, `worker_verification_identity`, `worker_verification_documents` | An account may own one executor profile. A profile may have one verification identity and multiple supporting documents. The profile records submission, reviewer, decision status, and timestamps. Account phone verification and executor approval are separate facts. |
| `worker_skills`, `executor_profiles_preferred_categories`, `worker_availability` | A profile–skill pair has one proficiency and experience record. A Django-generated junction connects profiles to preferred task categories. Each availability row describes a weekday and time interval. Its end must follow its start, and the same profile cannot register an identical slot twice. |
| `executor_service_neighborhoods` | A profile may cover an entire city or list neighborhoods. Names are unique per profile after case folding. A neighborhood is stored as text. Radius coverage uses a separate latitude, longitude, and radius on the profile, with a check requiring all three values together or all three null. |
| `otp_challenges`, `captcha_challenges`, `captcha_proofs`, `google_captcha_sessions` | OTP challenges belong to a user and are unique per user and purpose. CAPTCHA records have their own lifetimes. Expiry, attempt counts, proof digests, and consumption timestamps support the different verification flows. |

The verification identity stores encrypted national ID and IBAN values, last-four display fields, and a unique national ID hash. Document rows hold file references, names, MIME types, and sizes. Keeping verification material under the profile allows profile review and document access to be handled separately from ordinary account reads. [Account models and constraints](../backend/accounts/models.py)

## Task definition, discovery, and pricing

A row in `tasks` belongs to one employer and one category. It stores the requested service, wage budget, optional expense cap, execution window, proposal deadline, and delivery criteria. Database checks require a duration of 1–300 minutes, nonnegative budget values, and an execution window whose end follows its start. `reposted_from_task_id` optionally links a new task to its predecessor.

| Tables | Design and access pattern |
| --- | --- |
| `task_categories`, `skills`, `task_required_skills` | Categories form a hierarchy through `parent_category_id`. Skills can belong to a category. The task–skill junction uses `(task_id, skill_id)` as its primary key and records importance and selection source. Executors and tasks refer to the same skill catalog. |
| `task_locations` | Each stop belongs to a task and has a `stop_order`, city, region, and required approximate point. A separate nullable exact point and binary address-ciphertext column support private location details. Both point columns use PostGIS `geography(Point,4326)`. Discovery uses `ST_DWithin` on the approximate point with a radius in meters. The GiST index `taskloc_approx_gist` supports that search. |
| `task_attachments`, `saved_tasks` | An attachment records the task, uploader, storage key, filename, MIME type, and size. A saved task is a bookmark owned by a user. A unique user–task pair prevents duplicate bookmarks, and a user/time index supports newest-first retrieval. |
| `price_estimates` | Each estimate belongs to a requester and category. Its task link is optional, so an estimate can exist before a task does. The row captures inputs, model version, explanation, and suggested range. A database check requires the minimum amount to be no greater than the maximum. |

Public discovery reads open tasks and their approximate locations. Exact locations and verification documents belong to access-controlled workflows. The discovery app queries existing marketplace tables. The recommendation service also has a dedicated cache for synthetic embeddings, described under infrastructure below. [Task models](../backend/tasks/models.py) · [Geographic search](../backend/tasks/views.py) · [Recommendation data sources](AI.md#3-discover-tasks-that-fit-the-executor)

## Bidding, execution, and task history

A bid belongs to one task and one executor profile. `bids` stores the proposed wage and duration, message, optional expiry, and status. The pair `(task_id, executor_profile_id)` is unique. A second, partial unique index on `task_id` applies to rows whose status is `ACCEPTED`. This permits competing bids while enforcing a single accepted bid even under concurrent writes. The allowed bid statuses are `ACTIVE`, `ACCEPTED`, `REJECTED`, `WITHDRAWN`, and `EXPIRED`. Changes are recorded in `bid_status_history`. [Bid schema](../backend/offers/models.py)

Task state has its own history. A draft starts with a `task_status_history` row from SQL null to `DRAFT`. For later transitions, the service locks the task, validates the event and actor, increments `tasks.version`, and writes the new status and history row in the same transaction. The history records the previous and next state, actor, reason, timestamp, and event metadata. Bid selection locks the task before the bid. The database validates status values, while the transition engine checks whether a particular change is legal and whether it has the required evidence. [Task transition engine](../backend/tasks/lifecycle/engine.py) · [Bid decision service](../backend/offers/employer_bid_decisions.py)

| Stage | State change and supporting records |
| --- | --- |
| Publication and selection | Publishing moves `DRAFT → OPEN` and sets `published_at`. Selecting a bid before the proposal deadline records its reference and moves the task to `FUNDING_PENDING`. Confirmed funding with a held reservation permits `ASSIGNED`. Failed funding can return it to `OPEN`. |
| Work and delivery | The assigned executor starts work in `IN_PROGRESS`. Each `task_progress_reports` row references the task and executor. A check restricts progress to 25, 50, 75, or 100 percent. Final submission uses `task_deliveries`, whose unique task FK allows one delivery with a summary and evidence URLs. The submission transition to `SUBMITTED` requires an evidence reference. |
| Approval and completion | Approval moves a submitted task to `APPROVED`. Financial confirmation is required for `APPROVED → COMPLETED`. The settlement row explains the actual allocation. |
| Cancellation, expiry, and dispute | An open task can expire when its proposal deadline elapses. An assigned or in-progress task can enter `CANCELLATION_REVIEW`. Review can lead to cancellation or a dispute. A submitted task can also enter `DISPUTED`. Arbitration requires a recorded decision and financial evidence. `COMPLETED`, `CANCELLED`, and `EXPIRED` are terminal states. |

Urgency is a scheduling attribute. Soft deletion is recorded separately in `deleted_at`, and the engine rejects transitions for a deleted task. Both fields can therefore be interpreted without changing the meaning of historical state values. [Execution models](../backend/execution/models.py) · [Allowed transitions](../backend/tasks/lifecycle/states.py) · [Lifecycle diagram](src/mermaid-diagram.png)

## Wallets, escrow, and the transaction ledger

Each user can have one `wallets` row. It records the currency and two nonnegative balances: available funds the user can spend, and reserved funds held against obligations. A hold moves an equal amount from available to reserved. For example, reserving 30,000 IRR from a wallet with 100,000 IRR available and zero reserved leaves balances of 70,000 and 30,000. The corresponding `wallet_transactions` entry has an available delta of −30,000 and a reserved delta of +30,000. The wallet total is unchanged, and the entry explains why its spendable balance fell.

| Record | What it establishes |
| --- | --- |
| `wallet_deposits` | A top-up attempt has a positive amount, wallet, status, provider details, and idempotency key. A verified successful callback links the deposit to its credit through a unique, optional ledger FK. A wallet/key pair is unique, as is a provider/reference pair when the reference is present. |
| `escrow_reservations` | A hold connects a task, its selected bid, and the funding wallet. It stores labor, expense allowance, fee amounts, rates in basis points, and currency. A check enforces `amount = labor_amount + expense_amount + employer_fee_amount`. A partial unique index allows at most one reservation per task in the set `INITIATED`, `HELD`, `DISPUTED`, `PARTIALLY_SETTLED`. The human-readable `public_reference` and UUID `operation_reference` are individually unique. |
| `wallet_transactions` | Each posted entry identifies a wallet, transaction type, direction, positive amount, balance deltas, and operation reference. Task and reservation references are optional so the same ledger can record a deposit or a task-related movement. The model and its queryset guard posted entries against mutation through the ordinary ORM. The wallet/type/idempotency-key tuple prevents a duplicate posting for the same operation. |
| `idempotency_records` | A retry is identified by user, operation type, and idempotency key. The service compares the request fingerprint and can return the stored status and response body for a completed matching request. Reusing the key with different inputs, or retrying while the earlier operation is still processing, produces a conflict. |

The reservation's foreign keys ensure the referenced task and bid exist. Validating that the bid belongs to **that same task** requires a cross-row check in the application. During funding, the service updates the wallet, posts the ledger movement, and records the operation inside a transaction. This prevents a committed hold from leaving the wallet balance and its ledger entry out of step. [Financial models](../backend/payments/models.py) · [Wallet and funding services](../backend/payments/services.py) · [Retry handling](../backend/payments/idempotency.py)

### Expenses and final settlement

An `expense_claims` row identifies the task, reservation, executor, amount, and review outcome. Each `expense_receipts` row belongs to one claim and records a unique storage key, MIME type, and positive file size. Approval requires a reviewer, review time, and links to both the employer debit and worker credit. These links make it possible to trace a reimbursement from its receipt to both sides of the ledger. [Expense schema](../backend/payments/expense_models.py) · [Approval and reimbursement](../backend/payments/expense_services.py)

A reservation can have at most one final allocation in `escrow_settlements`. The settlement service subtracts reimbursements already paid before deciding how much remains to release or refund. The row records the strategy, amounts, operation reference, reason, and creation time. Database checks enforce both reconciliation equations:

```text
held_amount     = released_amount + refunded_amount
released_amount = worker_credit_amount + platform_fee_amount
```

For example, if 80,000 IRR remains after reimbursements, a settlement recording a release of 65,000 and a refund of 15,000 accounts for the entire remaining hold. The release must in turn be fully explained by worker credit and platform fee. Ordinary employer approval uses `EMPLOYER_APPROVAL`. An arbitrated settlement records `FULL_RELEASE`, `FULL_REFUND`, or `PARTIAL_SETTLEMENT`. [Settlement service](../backend/payments/settlement.py) · [Arbitration strategies](../backend/payments/strategies.py)

## Disputes, ratings, and notifications

Each row in `disputes` has unique foreign keys to both its task and its escrow reservation. This permits one case per task and one per reservation. The opener, deciding user, ruling, currency, amounts, and lock and decision operation references identify who acted and which financial operation the case concerns. Each `dispute_evidence` row stores private-file metadata and its uploader. Each `dispute_status_history` row records one transition, with its actor, reason, timestamp, and metadata.

The case progresses through `OPEN → UNDER_REVIEW → DECIDED → CLOSED`. A decided or closed case requires a decision, deciding user, decision timestamp, operation reference, and reason. Only a closed case has a closure timestamp. The task's `DISPUTED` state identifies the stage of the work, the case status identifies the review stage, and the reservation plus settlement identify the financial outcome. [Dispute models](../backend/reviews/models.py) · [Case transition policy](../backend/reviews/dispute_lifecycle.py)

In `ratings`, the reviewer and reviewee are separate FKs to `users`. A database check prevents self-rating and bounds the score to 1–5. A unique `(task_id, reviewer_role)` pair allows one review from each side of the task. Visibility, moderator, and moderation timestamp support review of published feedback.

In `notifications`, the recipient is required and the actor is optional. The `entity_type` and `entity_id` fields identify the subject in application code. Their values do not create a database FK to that subject. A nonempty event key is unique per recipient, allowing event delivery to be retried. A check keeps `is_read` and `read_at` consistent. Recipient/time indexes support the inbox, unread filter, and action-required filter. [Notification schema and indexes](../backend/notifications/models.py)

## Normalization and intentional redundancy

### First through third normal form

| Principle | Dependency in the implemented schema | Practical effect |
| --- | --- | --- |
| **1NF — one value per relational attribute** | Each receipt, task attachment, and availability slot is represented by its own row. A claim's receipts share a `claim_id` and each has its own primary key. | A second receipt adds a row. Each receipt can have its own size, MIME type, and storage key. |
| **2NF — depend on the entire candidate key** | In `task_required_skills`, importance and source depend on the pair `(task_id, skill_id)`. In `user_roles`, the assignment time and granting user describe the pair `(user_id, role_id)`. | A skill can have a different importance on two tasks. Its catalog name is stored once in `skills`. |
| **3NF — remove transitive dependencies between non-key attributes** | A bid identifies its executor profile, which identifies its user. Account details live in `users`. Similarly, the task references a category, and its name and parent belong to `task_categories`. | Renaming a category updates one row. Updating account details does not require rewriting every bid from that executor. |

### Where the design retains derived values or documents

| Decision | Reason and consistency mechanism |
| --- | --- |
| Current task and bid status alongside history | Marketplace queries filter on the current row. History retains the transitions and actors needed for an audit. The task engine writes current state, version, and history atomically. |
| Wallet balances alongside ledger deltas | A balance check can lock one wallet row without summing its ledger on every operation. The financial service posts the entry and updates the balance in the same transaction. The signed deltas retain the movements needed to reconcile the balance. |
| Reservation total and direct task reference | The total fixes the amount held at funding time. The component-sum check enforces its arithmetic. Storing `task_id` alongside `bid_id` supports the per-task uniqueness rule and direct task lookups. Model validation checks agreement with the bid. |
| Historical inputs and replayable responses | `price_estimates.feature_snapshot` preserves the inputs used by a specific model version. `idempotency_records.response_body` preserves what the caller received. Recomputing either from current task data could change the result. |
| JSONB collections | `executor_profiles.work_interests` and `task_deliveries.evidence_urls` hold lists owned by a single record. Individual items have no independently enforced FK. Categories and skills, which need shared identity and cross-record queries, use junction tables. |

## Infrastructure, deletion behavior, and migrations

Django maintains `auth_group`, `auth_permission`, `auth_group_permissions`, and `django_content_type` for its permission system. VAKA's marketplace roles are held in `roles` and `user_roles`. `django_admin_log` links administrative activity to its actor and optionally its content type. `django_session` holds sessions, and `django_migrations` records applied migrations. The ERD uses the verified physical `bigint` type for `auth_group_permissions.id`.

PostGIS owns `spatial_ref_sys`, the spatial reference catalog. With persistent synthetic embedding caching enabled, Django's `m8_embeddings` cache uses `m8_embedding_cache`, with a primary key, serialized value, and expiry. This table is provisioned with `python manage.py createcachetable m8_embedding_cache` while the option is enabled. It has no FK to a marketplace user or task. [Cache configuration and provisioning](AI.md#backend-setup-and-provider-boundaries)

Django deletion behavior follows the purpose of each relationship. For example, deleting a user through the ORM can cascade to its role assignments, while deleting a granting user clears the nullable grantor reference on other assignments. A protected reference, such as a bid's task or a transaction's wallet, can block deletion of its parent. Task soft deletion preserves the task row and its history. These are distinct from SQL nullability and uniqueness, which are visible on the ERD's column pages.

To inspect pending schema changes in a development checkout, run these commands from `backend/` against the configured PostgreSQL database with PostGIS available:

```sh
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
python manage.py migrate --plan
```

Apply the reviewed migrations with `python manage.py migrate`. When a physical definition changes, reconcile the affected columns, keys, nullability, and indexes with the database catalog. Update the editable ERD first, export its PDF, and revise the domain or normalization section here if the change alters a relationship or consistency rule.
