# VAKA Backend — Local Testing Guide

## 1. Purpose and test runner

This guide explains how to prepare a local backend test environment, collect and run the automated tests, validate the API schema and synthetic AI dataset, and perform a basic API smoke test.

The supplied backend snapshot configures pytest in `backend/pytest.ini`:

```ini
[pytest]
DJANGO_SETTINGS_MODULE = config.settings
testpaths = tests
python_files = test_*.py
```

`pytest` and `pytest-django` are listed in `backend/requirements.txt`. Use **`python -m pytest` as the primary runner** for the configured `backend/tests/` suite. Pytest collects both pytest-style test functions and Django/DRF test classes.

The source inventory contains 62 configured test modules and 920 declared `test_*` functions/methods. This is a static count only. Use `--collect-only` to see the actual number collected in your current branch; parameterized tests can expand into multiple collected cases.

> **Important:** No test suite was executed while this guide was prepared. The commands below are instructions, not a claim that the current branch passes.

## 2. Prerequisites

- Windows 10/11 with PowerShell, or an equivalent shell.
- Python 3.13 for reproducing the supplied Windows virtual-environment version. The archive's `pyvenv.cfg` identifies Python 3.13.17. If the repository's CI/deployment configuration specifies a different supported version, align the local environment with that configuration.
- PostgreSQL with the PostGIS extension available.
- A dedicated local database and a database user allowed to create the isolated test database.
- Git and the backend source tree.
- Internet access only for installing Python packages. The default regression suite should use mocks for external provider boundaries and should not require live SMS, CAPTCHA, payment, or AI credentials.

The supplied backend archive does not include the CI workflow. Therefore, its Python/PostgreSQL CI versions and CI commands cannot be independently confirmed from this snapshot.

## 3. Prepare the local environment (Windows / PowerShell)

Run these commands from the repository root:

```powershell
Set-Location .\backend

# Confirm the Python launcher can find Python 3.13.
py -3.13 --version

# Create a virtual environment only if .venv does not already exist.
py -3.13 -m venv .venv

# If PowerShell blocks activation, allow scripts for this terminal only.
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned

.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If the project already has a working virtual environment, activate it instead of creating another one. A virtual environment is machine-specific; do not commit or distribute `.venv`.

Confirm the important tools are available:

```powershell
python --version
python -m pytest --version
python -m django --version
```

## 4. Configure a safe local database

Django settings load `backend/.env` and require the following database variables:

```dotenv
DB_NAME=vaka_local
DB_USER=vaka_test_user
DB_PASSWORD=replace-with-a-local-only-password
DB_HOST=127.0.0.1
DB_PORT=5432
SECRET_KEY=replace-with-a-local-only-secret
DEBUG=False
```

Use your own local PostgreSQL database and credentials. The values above are placeholders, not credentials for a shared environment.

### PostgreSQL and PostGIS requirements

The backend defines `TaskLocation` points using a custom PostgreSQL field with database type `geography(Point,4326)`. Discovery tests also exercise radius filtering. Consequently:

1. PostgreSQL must be running and reachable using the `DB_*` values.
2. The test database user must have permission to create the test database (or the test database must be provisioned by an administrator).
3. PostGIS must be installed and enabled in the database used by the tests. If pytest creates its test database from a template, ensure the template used for that database already has PostGIS available.

An administrator can enable the extension in the appropriate local database/template with:

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
```

Do not run database setup or cleanup commands against production. Pytest-django normally creates an isolated test database using the configured database name with a `test_` prefix; do not manually point `DB_NAME` at a production database.

## 5. Pre-test checks

Run from `backend/` with the virtual environment active and `.env` configured:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
```

These commands check Django configuration and migration state. They do not replace the automated test suite.

Check what pytest will collect:

```powershell
python -m pytest --collect-only -q
```

If collection fails, resolve import/configuration errors before interpreting any test result.

## 6. Run the automated tests

### First run or after a schema/migration change

Create a fresh test database and run the full configured suite:

```powershell
python -m pytest --create-db -v
```

### Subsequent local runs

Reuse the existing test database to reduce setup time:

```powershell
python -m pytest --reuse-db -v
```

If a reused test database becomes stale after model or migration changes, rerun with `--create-db`.

### Run one test

```powershell
python -m pytest tests/test_delivery_settlement_e2e.py::DeliverySettlementE2ETests::test_delivery_approval_releases_escrow_exactly_once -vv
```

### Run high-priority financial and dispute tests

```powershell
python -m pytest tests/test_delivery_settlement_e2e.py tests/test_atomic_bid_assignment.py tests/test_expense_claims.py tests/test_dispute_settlement.py tests/test_wallet_models.py tests/test_wallet_services.py tests/test_wallet_api.py -v
```

### Run authentication and security tests

```powershell
python -m pytest tests/test_auth_api.py tests/test_otp_service.py tests/test_captcha_security.py tests/test_cors_security.py tests/test_global_exception_handler.py -v
```

### Run task, bidding, and execution tests

```powershell
python -m pytest tests/test_tasks_api.py tests/test_task_discovery.py tests/test_task_lifecycle_fs.py tests/test_offers.py tests/test_execution_start_api.py tests/test_executor_workspace.py tests/test_employer_task_monitoring.py -v
```

### Run worker profile and verification tests

```powershell
python -m pytest tests/test_profile_api.py tests/test_profile_avatar_api.py tests/test_public_worker_profile_api.py tests/test_worker_availability.py tests/test_worker_preferences.py tests/test_worker_service_area.py tests/test_worker_service_neighborhoods.py tests/test_worker_skills_api.py tests/test_worker_skill_services.py tests/test_worker_statistics.py tests/test_worker_verification_application.py tests/test_worker_verification_foundation.py tests/test_worker_verification_identity_contract.py tests/test_worker_verification_upload.py tests/test_worker_verification_admin.py tests/test_worker_verification_lifecycle.py -v
```

### Run AI-related backend tests

```powershell
python -m pytest tests -k "ai" -v
```

The `-k` expression selects tests whose names/collection keywords match `ai`. Review the collected output to confirm the intended modules were selected.

## 7. Validate API schema and synthetic AI data

### OpenAPI schema validation

From `backend/`:

```powershell
python manage.py spectacular --file "VAKA Platform API.yaml" --validate
```

Review any warnings. A schema-generation warning is not automatically a failing functional test, but new or changed API paths and response types should be checked against the implementation.

### Synthetic M8 dataset validation

From `backend/`:

```powershell
python ai/datasets/validate_dataset.py
```

This script checks the deterministic synthetic dataset's identifiers, catalogue relationships, task constraints, history summaries, relevance labels, worker split, and metadata counts. It does not call Django, a database, or an external AI provider, and it is not a substitute for the AI test modules.

## 8. Optional manual API smoke test

Use only a disposable local environment and synthetic accounts. The purpose is to verify the running API and the JWT-protected user journey, which is different from tests that use `force_authenticate()`.

1. Start the local backend using the project's normal development command.
2. Call `GET /api/health/` and confirm that the service returns its healthy response.
3. Register or prepare a local employer account and authenticate using the actual login endpoint. Obtain a fresh JWT access token.
4. As the employer, create a task with `POST /api/tasks/`. Confirm the response is `201` and the initial status is `DRAFT`.
5. Publish the task using `POST /api/tasks/{task_id}/publish/`. Confirm the response is `200` and the task becomes `OPEN`.
6. Authenticate as a separate approved/active executor and call `GET /api/discovery/tasks/`. Confirm that the task is visible only while its status, deadlines, and visibility conditions allow it.
7. Submit a bid using `POST /api/offers/bids/`. As the employer, inspect the task's bids using `GET /api/offers/employer/tasks/{task_id}/bids/`.
8. If testing the complete execution path, accept the bid using the employer bid-accept endpoint, then start the task as the assigned executor with `POST /api/tasks/{task_id}/start/`.
9. Submit delivery as the executor using `POST /api/executor/tasks/{task_id}/delivery/`. Read it as the employer using `GET /api/employer/tasks/{task_id}/delivery/`, then approve it using `POST /api/employer/tasks/{task_id}/approve-delivery/`.
10. Check the task status, escrow status, wallet balances, settlement record, and ledger entries in the local database.

Use separate employer and executor accounts. Do not use a client-supplied flag or manually edited balance as proof of funded escrow. The backend's verified hold/reservation service is the authoritative financial boundary.

**HTTP interpretation**

- `401`: missing, invalid, or expired authentication.
- `403`: authenticated actor lacks the required role, ownership, or eligibility.
- `400`: request validation failed.
- `404`: resource not found or deliberately hidden from an unauthorized actor.
- `409`: a state transition, idempotency, or business-rule conflict.
- `429`: configured rate limit was exceeded; inspect `Retry-After` when returned.

Never paste live JWT access/refresh tokens, passwords, provider secrets, or private user information into chat, screenshots, issues, or test reports.

## 9. Save a reproducible test report (PowerShell)

Run from `backend/`:

```powershell
New-Item -ItemType Directory -Force ..\test-artifacts | Out-Null

python -m pytest --reuse-db -v *> ..\test-artifacts\backend-pytest.log
$pytestExitCode = $LASTEXITCODE

Write-Host "pytest exit code: $pytestExitCode"
Get-Content ..\test-artifacts\backend-pytest.log -Tail 40
```

Capture `$LASTEXITCODE` immediately after the pytest command. Exit code `0` indicates pytest completed successfully; a non-zero code must be investigated. Keep the full log with the branch/commit details and redact secrets or personal data before sharing it.

Use this template in a PR or test evidence report:

```markdown
### Backend test evidence
- Date/time and timezone:
- Branch:
- Commit SHA:
- Python version:
- PostgreSQL version / PostGIS:
- Command:
- Scope / test modules:
- Collected:
- Passed:
- Failed:
- Skipped / xfailed:
- Duration:
- Exit code:
- Result: PASS / FAIL / BLOCKED / NOT RUN
- Log or CI link:
- Related issue(s):
```

## 10. Test discovery boundaries and limitations

- The configured default pytest root is `backend/tests/`. Files under `backend/ai/experiments/` are outside `testpaths=tests` and are not part of the default suite.
- Some AI experiment scripts initialize an AvalAI client at import time and require provider credentials/network access. Do not run them as part of the normal offline regression suite. Execute them only as explicit, approved provider smoke tests.
- The archive also contains a duplicate nested path `backend/backend/tests/`; it is outside the configured default test root and is not included by the documented default command.
- The application-level `tests.py` files in the supplied snapshot are empty placeholders; the main test inventory is under `backend/tests/`.
- Backend API tests do not prove browser rendering, frontend behavior, or cross-browser compatibility. The supplied archive does not contain the frontend tree.
- Targeted concurrency tests do not replace production-scale load, soak, or multi-instance testing.
- External SMS, CAPTCHA, AI, and payment provider mocks verify application behavior at the boundary, not live provider uptime or contract compatibility.
- The synthetic AI dataset is not real-world ground truth. See [test-strategy.md](test-strategy.md) for its structure and limitations.
- The supplied backend archive does not include the CI workflow or a coverage/Codecov configuration. Do not report CI or coverage results based on this guide alone.

## 11. Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| `KeyError: DB_NAME` (or another `DB_*` variable) | `.env` is missing, misplaced, or the variable is not set. | Put `.env` in `backend/` and check all five required `DB_*` values. |
| PostgreSQL connection refused | Server is stopped or host/port are incorrect. | Start PostgreSQL and verify `DB_HOST` / `DB_PORT`. |
| Permission denied while creating test database | The configured database user lacks test database creation privileges. | Grant the required local test permission or ask the database administrator to provision the test database. |
| `type "geography" does not exist` or a PostGIS function error | PostGIS is not enabled in the database/template used for tests. | Enable PostGIS in the local test database or its creation template. |
| Tests fail only with `--reuse-db` after model changes | The retained test database has an outdated schema. | Recreate it with `python -m pytest --create-db -v`. |
| `ModuleNotFoundError` for Django, DRF, or pytest-django | The wrong virtual environment is active or dependencies are missing. | Activate `.venv` and rerun `python -m pip install -r requirements.txt`. |
| No tests collected | Command was run from the wrong directory, or the current branch has a different test layout. | Run from `backend/`, inspect `pytest.ini`, and use `python -m pytest --collect-only -q`. |
| PowerShell blocks virtualenv activation | Script execution policy prevents activation in the current terminal. | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` and activate again. |

## 12. Safety checklist

- [ ] The configured database is local/disposable and not production.
- [ ] PostGIS is available to the test database.
- [ ] `.env` and `.venv` are not committed.
- [ ] Test users, phone numbers, files, and financial values are synthetic.
- [ ] External provider tests are mocked unless an approved sandbox run is explicitly intended.
- [ ] The current branch and commit are recorded.
- [ ] The test result is reported only after reviewing the actual command output.
