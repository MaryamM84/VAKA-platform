# Sprint 4 — Test Report

## Verified historical CI run

| Field | Value |
| --- | --- |
| Workflow | VAKA CI/CD |
| Run | [48592985832](https://github.com/MaryamM84/VAKA-platform/actions/runs/48592985832) |
| Branch | `main` |
| Commit | `e5c4b58f7f7d936cb8d8a15fada7286a7e6d7cdf` |
| Date | 10 December 2026 (UTC) |
| Backend command | `python manage.py test` |
| Backend test environment | Python 3.12, PostGIS 16-3.4 |
| Tests found / run | 634 / 634 |
| Time | 166.330 seconds |
| Result | OK; Django system check reported no issues |
| Frontend | `npm ci`, `npm run lint`, `npm run build` succeeded |
| Publish Docker Images | Success |
| Deploy to VPS | Success; frontend and backend verification steps succeeded |

Source: [Test and Build job log](https://github.com/MaryamM84/VAKA-platform/actions/runs/48592985832/job/149317755992). The reported output was observed in the GitHub Actions log:

```text
Ran 634 tests in 166.330s
OK
Found 634 test(s).
System check identified no issues (0 silenced).
```

[PR #97](https://github.com/MaryamM84/VAKA-platform/pull/97) separately reports a local run of 634 tests in 199.492 seconds, OK. That is a PR-author-reported run, not the CI run above. The PR notes non-blocking Swagger schema warnings and JWT key-length warnings.

The CI run exposed two Docker build artifacts (IDs `16428291196` and `16427462350`); they are not test report archives or demo evidence. CI does not contain a test-report upload step in the reviewed workflow. The log excerpt above is the stored test-report evidence, not a fabricated report or screenshot.

## Relevant existing regression suites

| Suite | Coverage to review |
| --- | --- |
| `tests.test_execution_start_api`, `tests.test_executor_workspace` | Assigned/verified worker, verified hold, progress, delivery and state guards |
| `tests.test_employer_task_monitoring` | Ownership and assigned executor visibility |
| `tests.test_expense_claims` | Claims, receipts, expense caps and reimbursement |
| `tests.test_wallet_api`, `tests.test_wallet_services`, `tests.test_wallet_models` | Financial records and settlement behavior |
| `tests.test_dispute_settlement` | Dispute lifecycle, role restrictions, arbitration strategies, ledger and idempotency |
| `tests.test_task_lifecycle_fs`, `tests.test_api_schema` | State-machine and API contract regression |
| `tests.test_sprint4_schema_examples` | **New proposed test**: examples, content types, required headers and reconciliation |

## New documentation branch checks (pending)

From `backend/` with the project's configured test DB and venv:

```bash
python manage.py check
python manage.py test tests.test_api_schema tests.test_sprint4_schema_examples --keepdb
python manage.py test tests.test_execution_start_api tests.test_executor_workspace tests.test_employer_task_monitoring tests.test_expense_claims tests.test_dispute_settlement --keepdb
python manage.py spectacular --file 'VAKA Platform API.yaml' --validate
python manage.py test --keepdb
```

Record the actual run URL, commit, test count, duration and outcome after the branch is tested. Historical 634-test success must not be used as evidence that the new documentation changes passed.
