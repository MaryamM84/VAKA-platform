# VAKA Backend — Test Strategy and Test Data

## 1. Purpose and scope

This document describes the risk-based test strategy for the VAKA backend, the existing automated test coverage, the structure and requirements of synthetic test data, and the known reasons why some scenarios are not fully covered.

It is intended to be read together with [TESTING.md](TESTING.md), which contains the local setup and execution instructions.

**Reviewed source layout:** the supplied backend snapshot, with `backend/` as the Django project root and `backend/tests/` as the configured pytest test directory. Repository-relative links in this document assume that this file is stored in `docs/`.

**Evidence boundary**

- The supplied snapshot contains `pytest.ini`, `requirements.txt`, Django settings, application code, and the backend test modules.
- A static source inventory found **62 test modules and 920 declared `test_*` functions/methods** under `backend/tests/`. This is a source-code count, not an executed test result. Pytest parameterization can make the number of collected test cases higher.
- No test run was executed while preparing this documentation. A passing result must only be reported after running the commands in [TESTING.md](TESTING.md) against the target branch and recording the actual output.
- The supplied backend archive does not contain the repository's CI workflow or frontend source tree. CI runtime, CI triggers, browser tests, frontend tests, and CI report publication therefore cannot be verified from this snapshot.
- This documentation covers the four requested documentation areas: strategy and priorities, local execution, synthetic test data, and coverage limitations. CI/Codecov integration is not implemented here.

## 2. Test strategy

### 2.1 Objectives

The test approach is designed to:

1. Protect wallet balances, escrow reservations, settlement calculations, refunds, and ledger integrity.
2. Prevent unauthorized state transitions and access to private user, task, receipt, and verification data.
3. Verify the task lifecycle from creation and publication through bidding, assignment, execution, delivery, and settlement.
4. Validate API input/output contracts, role permissions, and failure responses.
5. Keep unit and integration tests deterministic by isolating external services and using synthetic data.
6. Make known gaps visible instead of treating untested behavior as implicitly verified.

### 2.2 Test layers and techniques

| Layer | Purpose | Existing implementation / technique |
| --- | --- | --- |
| Unit and service tests | Validate business rules, calculations, normalization, fallback logic, and state policies without exercising a full HTTP workflow. | Plain pytest tests and Django `SimpleTestCase` / `TestCase`; examples include AI ranking, pricing, fee calculations, OTP services, and task state-machine rules. |
| API integration tests | Verify request validation, response status/body, authentication, permissions, and persisted model changes. | Django REST Framework `APITestCase` / `APIClient`; many tests use `force_authenticate` to isolate endpoint authorization from token issuance. |
| Transaction and financial integration tests | Verify real database transactions, rollback, idempotency, ledger entries, and balance reconciliation. | `APITransactionTestCase` / `TransactionTestCase`, real wallet and escrow services, and database refresh/assertions. |
| Concurrency tests | Exercise competing writes and overlapping requests against the database. | Thread pools, barriers, separate database connections, and transaction-aware test cases. These are targeted race-condition tests, not a substitute for distributed load testing. |
| Contract and schema tests | Detect API path, schema, response, and example regressions. | `test_api_schema.py`, `test_sprint4_schema_examples.py`, and `drf-spectacular` validation. |
| External-boundary tests | Verify behavior when a provider succeeds, fails, times out, or returns invalid data. | `unittest.mock.patch`, pytest `monkeypatch`, and mock responses. These tests do not prove that a live provider is available. |
| Manual smoke tests | Verify a real local API process and the main user journey using separate accounts and JWTs. | The checklist in [TESTING.md](TESTING.md). Manual results must be recorded separately from automated results. |

The project declares `pytest` and `pytest-django` in `backend/requirements.txt`; `backend/pytest.ini` sets `DJANGO_SETTINGS_MODULE=config.settings`, `testpaths=tests`, and `python_files=test_*.py`. Use pytest as the primary runner for the configured `backend/tests/` suite. It collects both pytest-style functions and Django `unittest`/DRF test classes. Do not assume that a Django-only test command executes the same pytest function inventory.

### 2.3 Risk-based priorities

The following priorities are the recommended execution policy. They are documentation-level risk classifications, not labels already assigned in the source code.

| Priority | Risk area and representative scenarios | Main test modules | Expected exit condition |
| --- | --- | --- | --- |
| **P0 — Critical** | Incorrect or duplicate escrow reservation/release/refund; incorrect fee or balance calculation; ledger inconsistency; transaction rollback; idempotency-key replay or conflict; competing bid acceptance or settlement. | `test_atomic_bid_assignment.py`, `test_delivery_settlement_e2e.py`, `test_expense_claims.py`, `test_dispute_settlement.py`, `test_wallet_models.py`, `test_wallet_services.py`, `test_wallet_api.py`, `test_simulated_wallet_deposit.py` | No duplicate financial write; all persisted balances and ledger entries reconcile; failed operations leave no partial financial mutation. |
| **P0 — Critical** | Unauthorized access or state change; invalid role; JWT/OTP/CAPTCHA abuse; private verification/evidence/receipt exposure; bypass of dispute or escrow guards. | `test_auth_api.py`, `test_captcha_security.py`, `test_otp_service.py`, `test_execution_start_api.py`, `test_dispute_settlement.py`, `test_worker_verification_*.py`, `test_global_exception_handler.py` | Invalid actor, token, proof, state, or payload is rejected; private data is not exposed; sensitive operations remain protected. |
| **P1 — High** | Task creation, publication, lifecycle, discovery, bidding, executor assignment, delivery, progress, profile, skills, availability, service area, verification, and notifications. | `test_tasks_api.py`, `test_task_discovery.py`, `test_task_lifecycle_fs.py`, `test_offers.py`, `test_executor_workspace.py`, `test_employer_task_monitoring.py`, `test_worker_*.py`, `test_notifications.py`, `test_profile_api.py` | Valid user journeys succeed; invalid input and unauthorized transitions fail; persisted state and API responses agree. |
| **P1 — High** | AI task consistency, price suggestion, recommendation ranking, source selection, caching, and provider fallback. | `test_ai_*.py` modules under `backend/tests/` | Deterministic synthetic/offline behavior is correct; invalid provider output is rejected or falls back safely; live data is not confused with demo fixtures. |
| **P2 — Normal** | API schema examples, health response, landing/catalog endpoints, rating summaries/moderation, CORS behavior, and standardized error envelopes. | `test_api_schema.py`, `test_sprint4_schema_examples.py`, `test_health.py`, `test_landing_api.py`, `test_ratings_api.py`, `test_cors_security.py`, `test_global_exception_handler.py` | Public contracts and expected non-financial behavior remain stable; warnings and known limitations are recorded. |

**Execution policy**

- Run the focused P0 suite whenever a change touches payments, escrow, assignment, lifecycle, authentication, permissions, private files, or dispute handling.
- Run the affected P1 modules for every change to the corresponding feature.
- Run the complete configured pytest suite before merging a backend change or preparing a release candidate.
- Run manual smoke checks when authentication, external configuration, deployment settings, or end-to-end API behavior changes.
- A test is not considered passed because it exists. Record the branch, commit, command, exit code, and actual result.

## 3. Existing coverage map

The following map describes test code present in the supplied snapshot. It is not a claim that every test has been executed on the current working branch.

| Feature area | Representative test files | Main behaviors exercised |
| --- | --- | --- |
| Authentication, OTP, CAPTCHA, and security | `test_auth_api.py`, `test_otp_service.py`, `test_captcha_security.py`, `test_cors_security.py`, `test_global_exception_handler.py` | Registration and login, JWT refresh/verification, OTP expiry/cooldown/attempt limits, mocked SMS delivery, Google reCAPTCHA verification behavior, local CAPTCHA fallback, action-bound one-time proofs, throttling, hostname checks, and error redaction. |
| Tasks, lifecycle, discovery, and categories | `test_tasks_api.py`, `test_task_lifecycle_fs.py`, `test_task_discovery.py`, `test_category_management.py` | Input validation, employer ownership, draft/publish transitions, terminal states, location ordering, public discovery, filters, pagination, and private-location protection. |
| Offers and assignment | `test_offers.py`, `test_atomic_bid_assignment.py` | Bid creation and updates, employer review, eligibility, assignment preview, single accepted bid, idempotency, rollback, and concurrent acceptance. |
| Execution and delivery | `test_execution_start_api.py`, `test_executor_workspace.py`, `test_employer_task_monitoring.py`, `test_delivery_settlement_e2e.py` | Verified escrow requirement before starting, executor eligibility, workspace permissions, delivery submission, employer visibility, and settlement. |
| Wallet, escrow, expenses, and disputes | `test_wallet_api.py`, `test_wallet_models.py`, `test_wallet_services.py`, `test_simulated_wallet_deposit.py`, `test_expense_claims.py`, `test_dispute_settlement.py` | Balance invariants, reservation, fee snapshots, receipts, private evidence, reimbursements, refunds, full/partial arbitration awards, replay protection, and ledger consistency. |
| Worker profile and verification | `test_profile_api.py`, `test_profile_avatar_api.py`, `test_public_worker_profile_api.py`, `test_worker_verification_*.py` | Profile ownership, avatar validation and storage, public profile fields, application lifecycle, identity contract, document uploads, private downloads, and admin review. |
| Worker preferences and capability | `test_worker_availability.py`, `test_worker_preferences.py`, `test_worker_service_area.py`, `test_worker_service_neighborhoods.py`, `test_worker_skills_api.py`, `test_worker_skill_services.py`, `test_worker_statistics.py` | Availability overlap and concurrency, timezone and weekday validation, preference rules, coordinates/radius, neighborhoods, skills, and profile statistics. |
| AI and recommendation features | `test_ai_*.py` | Adapter contracts, mock and provider behavior, pricing rules, historical/synthetic source selection, task consistency, recommendation ranking, semantic embedding cache, fallback behavior, and API integration. |
| Other platform services | `test_notifications.py`, `test_ratings_api.py`, `test_landing_api.py`, `test_health.py`, `test_api_schema.py`, `test_sprint4_schema_examples.py`, `test_frontend_api_gaps.py` | Notification events and reminders, ratings and moderation, landing/catalog responses, health, schema contracts, and backend API behavior relevant to frontend integration. `test_frontend_api_gaps.py` is a backend API test, not a browser test. |

### 3.1 AT-06 — delivery and single settlement

The current snapshot includes a continuous API-level integration test:

`tests/test_delivery_settlement_e2e.py::DeliverySettlementE2ETests::test_delivery_approval_releases_escrow_exactly_once`

It creates synthetic employer/executor/task/bid/wallet records, then uses real API operations and financial services to accept the bid, reserve funds, start execution, submit delivery, read delivery as the employer, and approve the delivery. It verifies the resulting task and escrow states, wallet balances, settlement record, ledger entries, history, same-key replay, and rejection of a second settlement using a different key.

This is an API integration journey, not a browser-driven end-to-end test. The initial task and bid are prepared directly in the test database, and the test uses DRF authentication helpers rather than a browser login flow.

### 3.2 AT-07 and AT-08 — dispute and arbitration

`tests/test_dispute_settlement.py` contains separate integration cases for dispute opening, fund locking, party-only access, private evidence, pending-claim guards, rejection of ordinary employer approval for disputed escrow, arbiter authorization, full release, full refund, partial allocation, invalid state transitions, and idempotency conflicts.

The dispute fixture starts from a prepared submitted task, accepted bid, held reservation, and persisted delivery. These tests therefore concentrate on dispute and arbitration behavior rather than repeating the entire upstream task-creation journey.

### 3.3 Financial fixture examples

The AT-06 end-to-end fixture uses integer Iranian rials (IRR):

| Quantity | Expected value |
| --- | ---: |
| Accepted bid labor amount | 400,000 |
| Purchase/expense cap | 100,000 |
| Employer fee in the reservation | 40,000 |
| Total escrow held | 540,000 |
| Worker labor credit after worker fee | 380,000 |
| Worker fee | 20,000 |
| Employer fee | 40,000 |
| Total platform fees | 60,000 |
| Unused expense cap refunded | 100,000 |
| Employer total paid | 440,000 |

The test asserts that the held amount is fully reconciled between the released amount and the unused-expense refund, and checks the persisted wallet and ledger state. Other modules use different fixtures for expense claims and arbitration; do not assume every test uses the same amounts or commission snapshot.

## 4. Synthetic test data: requirements and structure

### 4.1 General requirements

- Use a dedicated local/test PostgreSQL database. Never point test commands at production or a shared live database.
- PostgreSQL must have the PostGIS extension available to the test database. `TaskLocation` uses a custom `geography(Point,4326)` field, and discovery tests exercise radius filtering.
- The test database user must have permission to create the isolated Django/pytest test database.
- Use synthetic users, phone numbers, tasks, bids, balances, documents, and evidence. Do not copy real identity documents, private receipts, real JWTs, or production user records into fixtures.
- Keep money as integer IRR amounts in financial assertions. Use unique idempotency keys for distinct operations.
- Ensure test-created files are written to temporary storage and cleaned up after each test.
- Use deterministic timestamps or freeze/construct time explicitly where a test depends on deadlines, expiry, or availability.

### 4.2 Fixture construction pattern

The supplied code primarily creates records in each test's `setUp()` / `setUpTestData()` method or in pytest fixture functions. No shared production database dump or central `conftest.py` fixture catalogue is present in the snapshot.

| Data entity | Typical synthetic structure | Test setup and isolation |
| --- | --- | --- |
| User and role | Synthetic `User` with a unique test phone, verified timestamp, and `UserRole` such as `EMPLOYER`, `EXECUTOR`, or `ARBITER`. | Created with `User.objects.create_user()` and roles with `Role.objects.get_or_create()` / `UserRole.objects.create()`. |
| Executor profile | `ExecutorProfile` with `profile_status=ACTIVE` and `verification_status=APPROVED` for eligible-worker scenarios; separate suspended, inactive, unapproved, or role-revoked users for negative cases. | Created per test. Tests deliberately vary profile and role state to validate authorization guards. |
| Category and skill | Active/inactive `TaskCategory` and related skill catalogue records. | Created in test setup or loaded from the AI dataset/catalog snapshots. |
| Task and locations | `Task` with title/description, category, integer IRR wage and purchase cap, duration, status, deadline/window timestamps, delivery criteria, and ordered `TaskLocation` records where relevant. | Created in `setUp()` or by helper methods; geospatial tests require PostGIS. |
| Bid and assignment | `Bid` tied to an executor profile and task, with proposed wage/duration and a status such as ACTIVE or ACCEPTED. | Created directly for isolated later-stage tests, or submitted/accepted through API calls in workflow tests. |
| Wallet and escrow | `Wallet` with available/reserved balances; `EscrowReservation`, `WalletTransaction`, `EscrowSettlement`, and idempotency records. | Financial tests call real reservation/settlement services and refresh persisted models. Do not replace these services with mocks in financial integration tests. |
| Delivery and dispute | `TaskDelivery`, progress records, `Dispute`, status history, and evidence references. | Some tests seed a submitted delivery to isolate a later workflow stage; AT-06 also submits delivery through the API. |
| Uploaded files | Small generated PNG/JPEG/PDF byte streams and `SimpleUploadedFile`. | `TemporaryDirectory`, `override_settings(PRIVATE_MEDIA_ROOT=...)`, and cleanup hooks keep private files out of persistent/shared storage. |
| External service responses | Mock SMS responses, Google verification responses, AI provider/embedding responses, and selected gateway boundaries. | `unittest.mock.patch`, pytest `monkeypatch`, or mock response objects. The mock represents the boundary behavior, not a live provider test. |

Many DRF API tests use `APIClient.force_authenticate()` to focus on business permissions and endpoint behavior. The separate authentication suite tests registration, password/OTP login, JWT issuance, refresh, expiry, and protected-endpoint token behavior. A test using `force_authenticate()` must not be described as proof of the JWT flow.

### 4.3 AI recommendation synthetic dataset

The repository includes a deterministic M8 synthetic dataset under `backend/ai/datasets/`:

| File | Purpose | Snapshot size |
| --- | --- | ---: |
| `categories.json` | Category catalogue snapshot with parent/child relationships. | 61 categories |
| `skills.json` | Skill catalogue snapshot associated with categories. | 82 skills |
| `workers.json` | Synthetic worker profiles, preferences, skills, service area, availability, and history summary. | 50 workers |
| `tasks.json` | Synthetic task records, status, budget, location, required skills, and time windows. | 330 tasks |
| `work_history.json` | Synthetic completed/cancelled task history and outcomes. | 855 records |
| `relevance_labels.json` | Worker/task relevance and ineligibility labels. | 50 worker label sets |
| `label_review.csv` | Expanded worker/task pair labels for audit and validation. | 16,500 pairs |
| `metadata.json` | Dataset version, seed, fixed reference time, counts, catalogue hashes, and split metadata. | 1 metadata record |

The metadata identifies this dataset as `vaka-m8-synthetic-v2`, generated with seed `406`, reference time `2026-12-14T07:00:00+03:30`, timezone `Asia/Tehran`, and coordinate order `[latitude, longitude]`. The recorded pair counts are 455 relevant, 4,651 eligible non-relevant, and 11,394 ineligible. The split contains 10 development workers and 40 evaluation workers.

**Important limitation:** the metadata explicitly describes labels as a deterministic authored persona/scenario rubric, not human-reviewed or independent real-world ground truth. These records are suitable for repeatable functional and offline ranking tests; they do not establish real-world recommendation accuracy, fairness, or production performance.

The separate `backend/ai/datasets/price_samples.json` contains 300 synthetic IRR wage samples in dataset version `vaka-pricing-demo-v2`. These are demonstration fixtures, not verified market prices.

The dataset can be checked independently, without Django or a provider call, using:

```powershell
python ai/datasets/validate_dataset.py
```

### 4.4 Test data safety and reset policy

- Let the test runner create and manage its isolated test database.
- Do not manually truncate or delete data in a production database.
- Do not store `.env`, API keys, passwords, JWTs, or real user data in test fixtures or test logs.
- Do not use real national identity documents or receipts for upload tests.
- Keep any optional live-provider experiment separate from the default offline regression suite.

## 5. Known coverage limitations and reasons

| Area not fully covered | Reason in the supplied snapshot | Recommended follow-up |
| --- | --- | --- |
| Live SMS provider behavior | Authentication/OTP tests mock the SMS sender and provider responses to keep tests deterministic. | Add a separately controlled provider sandbox/contract check if required; never make ordinary regression tests send real SMS. |
| Live Google reCAPTCHA availability | Tests mock Siteverify responses and exercise success, invalid response, hostname mismatch, outage, and fallback logic. | Keep provider sandbox verification separate from the offline suite and use test keys/approved hostnames. |
| Live AI provider quality and availability | Most AI tests use mock adapters, fixed responses, synthetic data, or monkeypatched provider calls. | Add opt-in sandbox smoke tests and a separately labelled, human-reviewed evaluation dataset before making quality claims. |
| Production payment gateway and bank payout | Wallet/escrow tests validate internal ledger accounting and gateway boundaries; they do not prove a real external payout or bank settlement. | Add provider contract/sandbox tests when a real payout integration is implemented. Keep simulated deposits explicitly restricted to isolated demo/test environments. |
| Browser-driven frontend journeys | The supplied archive contains backend code only. DRF `APIClient` tests do not exercise a browser, JavaScript UI, or cross-browser behavior. | Add browser E2E tests in the frontend/repository test layer and record browser/environment evidence separately. |
| Full authentication journey inside every business test | Many API tests use `force_authenticate()` to isolate the business rule. JWT behavior is tested separately in `test_auth_api.py`. | Keep the dedicated auth suite mandatory for authentication changes; add a JWT-backed smoke journey when validating a complete user flow. |
| Full upstream lifecycle before every dispute test | Dispute tests seed a submitted task, bid, delivery, and reservation to focus on the dispute stage. | Retain the focused tests; add a separate complete lifecycle journey if the product acceptance criteria require it. |
| Distributed load, soak, and deployment-scale race behavior | Targeted concurrency tests cover selected database races (for example bid assignment and overlapping availability), not production-scale traffic or multi-instance contention. | Add a load/concurrency test plan against an isolated staging environment with agreed volumes and thresholds. |
| Real-world AI relevance and price validity | M8 and pricing samples are synthetic; relevance labels are authored, not human-reviewed market ground truth. | Validate with a governed, consented, representative real-world dataset and human-reviewed labels before reporting model quality. |
| Numeric code coverage and Codecov reporting | The supplied backend snapshot has no visible coverage configuration or CI workflow, and `coverage`/Codecov is not declared in `requirements.txt`. | Treat coverage percentage and CI upload as a separate CI/tooling task. Do not invent or infer a coverage percentage. |
| Experimental AI scripts in the default test run | `pytest.ini` limits default discovery to `tests/`. Files under `ai/experiments/` are outside that path; some initialize live provider clients and require credentials/network access. | Run those experiments only as explicit, opt-in checks after reviewing their provider requirements. |
| Duplicate nested test path | The archive contains `backend/backend/tests/test_executor_workspace.py`, outside the configured `testpaths=tests` root. | Treat `backend/tests/` as the configured default suite. Review/remove the duplicate separately if it is still present in the working repository. |

## 6. Test evidence and reporting

For every test run used as acceptance evidence, record:

```markdown
### Backend test evidence
- Date/time and timezone:
- Repository branch:
- Commit SHA:
- Python version:
- PostgreSQL version / PostGIS availability:
- Command:
- Test scope / acceptance IDs:
- Collected / passed / failed / skipped / xfailed:
- Duration:
- Exit code:
- Result: PASS / FAIL / BLOCKED / NOT RUN
- Log or CI run link:
- Related defect/issue IDs:
- Retest commit and reviewer:
```

A source-code inventory, a successful historical run, or a test name is not evidence that the current branch passed. Keep logs sanitized and never attach secrets, JWTs, real identity documents, or production data.

## 7. Definition of done for this documentation scope

- [ ] The strategy and priority levels are documented and linked to existing test modules.
- [ ] The local test environment, database requirements, and execution commands are documented in `TESTING.md`.
- [ ] Synthetic fixtures, AI dataset structure, and test isolation are described.
- [ ] Known gaps and the reasons for them are explicit, with follow-up actions.
- [ ] No test pass count, coverage percentage, CI status, or staging result is claimed without current execution evidence.
