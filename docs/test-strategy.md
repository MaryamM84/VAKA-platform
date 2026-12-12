# VAKA — Sprint 4 Test Strategy

## Scope and evidence

**Task:** T4-W2-05 — Automated Tests in CI & Meaningful Test Documentation

**Related sprint items:** M4, M5, M6, AT-06, AT-07, AT-08; Automated Test Execution in CI; Meaningful Test Documentation.

**Dependencies:** T4-W2-02, T4-W2-03, T4-W2-04.

This document complements [TESTING.md](TESTING.md), [API.md](API.md), [dispute-settlement-api.md](dispute-settlement-api.md) and [strategy-pattern.md](strategy-pattern.md). It specifies the risk-based test approach, acceptance traceability, fixtures, local execution, reporting and QA handoff. The deployment guide in [PR #98](https://github.com/MaryamM84/VAKA-platform/pull/98) covers production infrastructure, not this test strategy.

Reviewed baseline: `main` at [`e5c4b58`](https://github.com/MaryamM84/VAKA-platform/commit/e5c4b58f7f7d936cb8d8a15fada7286a7e6d7cdf) and PR #98 head [`8543292`](https://github.com/MaryamM84/VAKA-platform/commit/85432920028fd5659d213530037f219fd8710ec7), reviewed 12 December 2026. PR #98 only adds `docs/DEPLOYMENT.md`; the automated test suites and CI workflow are inherited from its base. This strategy does not claim that a new branch has been tested until its own logs exist.

## 1. Test strategy and priorities

| Priority | Risk / scenario | Test approach | Exit expectation |
| --- | --- | --- | --- |
| P0 | Incorrect or duplicate escrow release, refund or award | DRF API integration with real PostgreSQL transactions, persisted balances and ledger assertions | No duplicate payment or unexplained balance change; one settlement per reservation |
| P0 | Unauthorized approval, dispute access or ruling; disputed funds released through ordinary approval | API authorization and state guard regressions | Reject invalid actor/state; no financial side effects |
| P0 | AT-06 delivery approval, AT-07 dispute opening, AT-08 referee allocation | Workflow integration tests and a continuous API smoke scenario | Expected task, escrow and dispute states; integer IRR reconciliation; replay behavior |
| P1 | Invalid progress/delivery/receipt input, pending expenses, private evidence exposure | Serializer validation, API tests, private temporary storage | Invalid input rejected; private records visible only to authorized actors |
| P1 | Contract mismatch and integration regressions | OpenAPI schema tests, assignment, wallet, lifecycle and employer-monitoring regression suites | Existing contracts preserved; required headers and supported state transitions documented |
| P2 | Client-side behavior and deployed service readiness | Frontend helper tests, lint, build and manual browser smoke | Build passes; UI and staging limitations reported separately |

Use the Django test runner (`python manage.py test`), which is the runner used in CI; this strategy does not introduce pytest or claim pytest/JUnit output exists. `APITestCase` exercises DRF endpoints with database isolation; `APITransactionTestCase` and `TransactionTestCase` cover real transaction behavior where required. Mock external dependencies or trusted gateway boundaries only for isolated tests. For financial integration, use the actual wallet and hold services and inspect database state after each operation.

## 2. Sprint 4 acceptance traceability

Source files are under `backend/tests/` unless otherwise noted. Test names below refer to the reviewed GitHub baseline, not a planned test suite.

| Acceptance item | Existing automated test(s) | Assertions and scope |
| --- | --- | --- |
| AT-06 — delivery submission | `test_executor_workspace.ExecutorWorkspaceTests.test_final_delivery_is_recorded_then_lifecycle_transitioned` | POST delivery returns 201, task becomes SUBMITTED, history refers to persisted delivery; duplicate returns 409 and only one delivery exists |
| AT-06 — single normal settlement | `test_expense_claims.ExpenseClaimTests.test_settlement_pays_net_labor_and_refunds_unused_expense_cap_once` | Employer approval 200; COMPLETED/RELEASED; exact balances, platform fee, unused expense refund; same-key replay returns original response without new ledger rows |
| AT-06 — negative settlement | `test_expense_claims.ExpenseClaimTests.test_settlement_rejects_pending_claims_and_worker_approval` | Pending claims prevent settlement; worker cannot approve; client-supplied amount is rejected; held funds remain reserved |
| AT-07 — dispute and fund lock | `test_dispute_settlement.DisputeSettlementAPITests.test_worker_opens_dispute_and_escrow_is_locked` | 201; task and escrow DISPUTED; dispute OPEN in history; funds remain reserved; normal HELD verification fails; dispute-held verification succeeds |
| AT-07 — guard against release | `test_dispute_settlement.DisputeSettlementAPITests.test_aged_disputed_escrow_cannot_be_settled_by_employer_approval` | Even an old disputed hold cannot be approved normally; 409; no balance, settlement or ledger mutation |
| AT-07 — claims and authorization | `test_dispute_settlement.DisputeSettlementAPITests.test_pending_purchase_claim_blocks_dispute_opening`; `test_only_task_parties_can_open_or_read_dispute` | Pending claim blocks opening; outsider denied; party list visibility and counters checked |
| AT-08 — full release and replay | `test_dispute_settlement.DisputeSettlementAPITests.test_arbiter_can_review_and_apply_full_release_once` | OPEN → UNDER_REVIEW → DECIDED → CLOSED; full remaining award; one release/award and settlement; replay does not duplicate credit |
| AT-08 — full refund | `test_dispute_settlement.DisputeSettlementAPITests.test_full_refund_returns_all_remaining_held_funds` | Zero release, full remaining refund; task CANCELLED; reserved balance zero; one refund ledger entry |
| AT-08 — partial allocation | `test_dispute_settlement.DisputeSettlementAPITests.test_partial_settlement_requires_exact_sum_and_records_reason` | One-Rial mismatch returns 409 without extra ledger writes; correct split reconciles to held amount; PARTIALLY_SETTLED/COMPLETED; decision reason stored |
| AT-08 — permissions and replay conflicts | `test_dispute_settlement.DisputeSettlementAPITests.test_non_arbiter_cannot_review_or_record_ruling`; `test_idempotency_key_cannot_be_reused_with_different_ruling`; `test_invalid_dispute_state_transitions_are_rejected` | Non-arbiter rejected; changed payload with reused key rejected; invalid lifecycle actions and missing key rejected |

The full baseline CI suite succeeded (section 6). These named tests are present in that baseline; their coverage is inferred from inspected assertions, not a separately observed verbose execution of each method. The ordinary settlement test prepares a submitted delivery directly in the database, and the dispute suite begins with a submitted task and persisted delivery. Thus the existing tests provide backend workflow/financial integration coverage from prepared states, not one uninterrupted browser or API journey from task creation to settlement. Execute the continuous scenario below before claiming strict end-to-end acceptance of AT-06; browser and independent staging verification remain separate.

## 3. Continuous workflow acceptance scenarios

Run against a disposable local or authorized test environment. Use distinct employer, approved active executor, ARBITER and outsider accounts. Prepare a funded assignment with a real internal wallet reservation, not a client-supplied escrow flag. Use a fresh task per settlement branch and unique idempotency keys per distinct financial operation.

### AT-06 — successful delivery and single escrow release

1. Prepare an accepted bid and verified HELD reservation with task ASSIGNED. Record employer available/reserved balance, worker balance and ledger count.
2. As the assigned executor, POST `/api/tasks/{task_id}/start/` without a body; expect 200 and IN_PROGRESS.
3. POST `/api/executor/tasks/{task_id}/delivery/` with a non-empty `summary` and optional unique HTTPS `evidence_urls`; expect 201 and SUBMITTED. Read the delivery as the employer via GET `/api/employer/tasks/{task_id}/delivery/`.
4. If there are expense claims, resolve every pending claim first. As the owning employer, POST `/api/employer/tasks/{task_id}/approve-delivery/` with no body and a unique `Idempotency-Key`; expect 200, COMPLETED and RELEASED.
5. Replay the same approval/key; expect the same response and no additional financial entries. Submit a new key after completion; expect 409 and unchanged balances. Verify a single `EscrowSettlement` for the reservation and the exact wallet/ledger reconciliation below.

### AT-07 — dispute opening and frozen funds

1. Use a different submitted task with verified HELD escrow and no pending expenses. Record the reserved amount and ledger count.
2. As the employer or accepted executor, POST `/api/tasks/{task_id}/disputes/` with `subject`, valid `reason_code` (e.g. `QUALITY`) and `description`; expect 201, dispute OPEN, task DISPUTED and escrow DISPUTED.
3. Confirm the hold remains reserved, no settlement exists and ordinary employer approval returns 409 without changing the ledger. Repeat the open request and confirm 409. As an outsider, verify that task dispute details are not visible.
4. If evidence is exercised, upload a synthetic file through the dispute evidence endpoint and verify authenticated download only. Never use real identity or receipt documents.

### AT-08 — referee decisions and exact allocation

1. As an active ARBITER, POST `/api/arbiter/disputes/{dispute_id}/start-review/` with no body; expect 200 and UNDER_REVIEW.
2. POST `/api/arbiter/disputes/{dispute_id}/decision/` with a reason of at least 10 characters and an `Idempotency-Key`. Test separate disputes for FULL_RELEASE, FULL_REFUND and PARTIAL_SETTLEMENT; full decisions omit amounts, partial requires both positive integer amounts.
3. Verify task/escrow outcomes: full release COMPLETED/RELEASED, full refund CANCELLED/REFUNDED, partial COMPLETED/PARTIALLY_SETTLED. The dispute becomes DECIDED. Confirm one settlement, correct actor/reason, exact balances and ledger entries.
4. Submit an invalid split on a separate undecided case before the correct ruling; expect 409 without mutation. Replay a successful request with the same key; expect no duplicate credit. Change the payload while reusing that key; expect 409. Non-ARBITER decisions must fail.
5. POST `/api/arbiter/disputes/{dispute_id}/close/` with no body after settlement; expect CLOSED without further money movement.

These are execution instructions and expected outcomes, not a record of a newly executed scenario.

## 4. Mock and fixture data structure

The project uses in-code fixtures (`setUp`), not a shared production data dump. Inspect [expense fixtures](../backend/tests/test_expense_claims.py) and [dispute fixtures](../backend/tests/test_dispute_settlement.py).

| Entity | Fixture / behavior |
| --- | --- |
| Users and roles | Distinct synthetic employer, worker, arbiter and outsider as appropriate; role records via `get_or_create`; synthetic phone numbers and verified timestamps |
| ExecutorProfile | ACTIVE, APPROVED for eligible workers; separate negative cases for ineligible users |
| Task and category | Active category, IRR, wage, purchase cap, valid relative execution/proposal timestamps; initial state appropriate to the scenario |
| Bid | One accepted worker bid after a real `reserve_funds_for_bid` call in financial fixtures |
| Wallet and escrow | Employer seeded with synthetic balance; actual reservation service creates a hold; assertions refresh persisted models |
| Delivery and disputes | Some fixtures seed `TaskDelivery` and SUBMITTED directly to isolate later workflow stages; separate workspace test submits delivery via HTTP |
| Files | `TemporaryDirectory`, `override_settings(PRIVATE_MEDIA_ROOT=...)`, Pillow-generated 20×20 PNG and `SimpleUploadedFile`; clean up after each test |
| Authentication / mocks | `APIClient.force_authenticate` selects actor, bypassing JWT issuance; `unittest.mock.patch` isolates the verified hold gateway in selected execution-start tests; financial settlement fixtures use real services |

### Financial test oracle (integer IRR)

The existing normal settlement fixture uses 3,000,000 labor, 20,000,000 expense cap, 30,000,000 opening employer balance, 10% employer fee and 5% worker fee for new reservations. It reimburses 17,000,000 expenses before final settlement.

| Quantity | Expected IRR |
| --- | ---: |
| Original reserve = labor + expense cap + employer fee | 23,300,000 |
| Remaining held = reserve − approved reimbursements | 6,300,000 |
| Net worker labor | 2,850,000 |
| Total platform fees | 450,000 |
| Unused expense refund | 3,000,000 |
| Worker total received (including receipts) | 19,850,000 |
| Employer total paid | 20,300,000 |
| Employer final available / reserved | 9,700,000 / 0 |

Check `2,850,000 + 450,000 + 3,000,000 = 6,300,000`. Already reimbursed expenses must not be paid again. Commission rates are snapshotted for the reservation; do not assume legacy reservations have the same rates.

The dispute fixture uses 400,000 labor, 100,000 expense cap and 40,000 employer fee, giving 540,000 IRR held with no approved reimbursements. Full release awards 540,000 to the worker; full refund returns 540,000 to the employer; partial example releases 300,000 and refunds 240,000. A 239,999 refund is invalid. The arbitration strategy does not charge an additional platform fee on the remaining disputed funds. In a separate manual scenario with prior reimbursement, subtract approved expenses before allocating the remainder.

## 5. Local execution guide (Windows / PowerShell)

Use the project's existing virtual environment and a dedicated local PostgreSQL/PostGIS database. CI uses Python 3.12 and PostgreSQL 16/PostGIS 3.4; match CI for reproducibility. Do not point test commands at a live server or production database. The test database user must be allowed to create the Django test database and use PostGIS. Configure the local `backend/.env` (DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT and local SECRET_KEY); never commit its values. If provisioning a new local server, ask the database administrator to enable PostGIS in the test database template or test database before migrations/tests, consistent with the CI workflow.

From the repository root, confirm the branch and commit; activate a pre-existing venv or create one if absent:

```powershell
git branch --show-current
git rev-parse HEAD
cd backend
# Only if a venv does not already exist:
# py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
```

Apply migrations only to the configured local development database if necessary (`python manage.py migrate`). Django creates/migrates its isolated test database when running tests. `--keepdb` reuses it; omit that option for a fresh test database when investigating stale state.

Focused acceptance suite with individual test names:

```powershell
python manage.py test tests.test_executor_workspace tests.test_expense_claims tests.test_dispute_settlement --keepdb -v 2
```

Run related regressions and API contract checks:

```powershell
python manage.py test tests.test_atomic_bid_assignment tests.test_execution_start_api tests.test_employer_task_monitoring tests.test_wallet_api tests.test_wallet_services tests.test_wallet_models tests.test_task_lifecycle_fs tests.test_api_schema --keepdb -v 2
python manage.py spectacular --file "VAKA Platform API.yaml" --validate
```

If the T4-W2-07 schema-example test is present on the current branch, include `tests.test_sprint4_schema_examples` in the focused schema run. Finally run the complete backend suite:

```powershell
python manage.py test --keepdb -v 2
```

For a shareable local report, save the actual output outside the checkout initially; inspect/redact before adding to evidence. Capture the exit code immediately (0 means success):

```powershell
python manage.py test tests.test_executor_workspace tests.test_expense_claims tests.test_dispute_settlement --keepdb -v 2 *> ..\..\sprint4-focused-tests.log
$LASTEXITCODE
Get-Content ..\..\sprint4-focused-tests.log -Tail 15
```

Frontend from the repository root, using Node.js 24 to match CI:

```powershell
cd frontend
npm ci
npm run lint
npm run build
node --test tests/assigned-tasks.test.mjs tests/task-payload.test.mjs tests/task-timer.test.mjs
```

Set the local `NEXT_PUBLIC_API_BASE_URL` as needed for a local browser smoke test. The three Node test files are existing helper tests; the reviewed CI workflow does not invoke them. No `npm test` script exists in the reviewed package. Run `npm run dev` for manual UI verification if necessary.

## 6. CI workflow and observed test reports

Source: [`.github/workflows/deploy.yml`](https://github.com/MaryamM84/VAKA-platform/blob/85432920028fd5659d213530037f219fd8710ec7/.github/workflows/deploy.yml).

- `pull_request` targets `main`; `push` is limited to `main` and `feat/docker-deployment`; manual `workflow_dispatch` is also available. A push to an arbitrary docs/feature branch without a PR does not independently trigger this workflow.
- `Test and Build` uses Ubuntu, PostGIS 16-3.4, Python 3.12 and Node.js 24. It runs `npm ci`, lint, build, enables PostGIS in `template1`, installs backend requirements and runs `python manage.py test`.
- A failing command fails its step/job (no `continue-on-error` on these checks). The publish job depends on successful tests; deploy depends on publish. Publishing/deployment are restricted to `main` push/manual runs. A passing PR check does not itself deploy.
- No dedicated JUnit/pytest/coverage artifact upload step is present. GitHub Actions text logs are the observed test evidence; Docker build artifacts are not test reports. Required branch protection cannot be inferred solely from workflow configuration.

| Evidence | Main baseline | PR #98 deployment-guide branch |
| --- | --- | --- |
| Date (UTC) | 2026-12-10 | 2026-12-10 |
| Commit | `e5c4b58` | `8543292` |
| Workflow run | [48592985832](https://github.com/MaryamM84/VAKA-platform/actions/runs/48592985832) | [48598153820](https://github.com/MaryamM84/VAKA-platform/actions/runs/48598153820) |
| Test job log | [149317755992](https://github.com/MaryamM84/VAKA-platform/actions/runs/48592985832/job/149317755992) | [149336506573](https://github.com/MaryamM84/VAKA-platform/actions/runs/48598153820/job/149336506573) |
| Django tests | 634 passed | 634 passed |
| Duration | 166.330 s | 171.291 s |
| Result / system check | OK / no issues | OK / no issues |
| Publish and deploy | Success | Skipped (PR) |

Observed PR #98 backend log excerpt:

```text
Ran 634 tests in 171.291s
OK
Found 634 test(s).
System check identified no issues (0 silenced).
```

PR [#97](https://github.com/MaryamM84/VAKA-platform/pull/97) separately reports a local full suite of 634 tests in 199.492 seconds, OK. The T4-W2-07 local schema check supplied on 12 December 2026 reports 9 tests in 1.207 seconds, OK, and 0 schema errors / 35 warnings (27 unique). That focused result does not establish financial regression success on the documentation branch.

Store or update the shared Sprint 4 report at `docs/evidence/sprint-4/test-report.md` once available (T4-W2-07). Keep one report rather than duplicating the full logs in multiple documents. Record the current branch's actual results after execution; no new run is claimed by this document.

## 7. QA coordination and defect reporting

Proposed responsibility split (module ownership must be confirmed by the team; no individual assignment or defect closure is asserted):

| Area | Responsible role | Evidence / action |
| --- | --- | --- |
| Execution and delivery | Execution module owner | Reproduce and correct delivery/state/permission defects; rerun workspace tests |
| Wallet, expense and settlement | Payments module owner | Check reconciliation, idempotency, ledger and rollback; rerun financial tests |
| Dispute and arbitration | Reviews module owner | Verify role checks, evidence access, state and ruling behavior; rerun dispute tests |
| CI and test documentation | QA/CI coordinator | Maintain test commands, acceptance matrix, run links and unresolved defects; coordinate regression runs |
| Frontend | Frontend module owner | Reproduce UI/API integration defects and run helper tests, lint/build and smoke checks |

For each defect, open or update a task/issue with acceptance ID, environment/commit, reproduction steps, expected vs actual result, sanitized evidence, severity, owner and fix PR. Module owners implement fixes on focused branches per [strategy.md](strategy.md). QA reruns the failing scenario and affected regressions, links the successful run, and closes the defect only after review. At least one other team member reviews each PR. Do not mark QA coordination complete until the actual owner assignments and retest evidence are recorded.

### Per-run reporting template

```markdown
- Date/time (UTC):
- Branch / commit:
- Environment and versions:
- Command / CI run URL:
- Acceptance IDs exercised:
- Tests found / run / passed / failed / skipped:
- Duration / exit code:
- Result (pass, fail, blocked, not run):
- Sanitized log / artifact link:
- Defects, owner and fix PR:
- Retest evidence / reviewer:
```

## 8. Uncovered areas and exit criteria

| Gap / limitation | Reason | Follow-up |
| --- | --- | --- |
| Continuous AT-06 journey in a single automated test | Existing delivery and approval coverage is split; settlement fixture seeds SUBMITTED directly | Run section 3 and add a continuous API regression if strict automation is required |
| Browser E2E and staging | DRF tests bypass the browser; PR #98 states independent staging is not established/verified | Record authorized browser smoke and staging evidence when available |
| Real JWT flow in financial scenarios | `force_authenticate` focuses integration tests on business logic; auth has separate tests | Exercise login/token flow in smoke scenario; run auth regression for changes |
| External payment/bank transfer | Settlement is internal wallet accounting; external payout is outside the reviewed workflow | Add provider sandbox/contract tests only when such integration exists |
| Automated timeout release | No automatic escrow timeout-release scheduler in reviewed code | Existing aged-dispute test checks ordinary approval fails; scheduler exclusion test required if implemented |
| Concurrent settlement requests and partial award with prior receipts | Reviewed suite covers replay and some transaction/assignment races; exact combined arbitration/reimbursement and simultaneous decision races not established by named cases | Add focused integration/concurrency tests if required; do not claim those exact scenarios passed |
| Quantitative coverage and structured reports | Reviewed CI does not collect coverage/JUnit reports | Add a separately reviewed CI reporting improvement if required |
| Existing schema warnings | Non-blocking serializer type hints, enum naming and operation ID collisions remain | Track separately from financial test success |

Exit gate: required automated checks pass on the target PR; P0 failures resolved or explicitly blocked; AT-06/07/08 results linked with actual execution evidence; documentation and report committed; QA ownership and independent review recorded. This file satisfies the dedicated test-strategy documentation deliverable when added to the repository, but it does not by itself satisfy execution, coordination or staging acceptance.
