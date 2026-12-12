# VAKA — Testing Guide

## Environment

Backend tests use Django's test runner and Django REST Framework API test classes in `backend/tests/`. The service uses PostgreSQL and PostGIS-dependent location queries, so local tests require a correctly configured test database and extension support.

Prerequisites: the project's supported local Python environment (historical local guide: 3.13; current CI: 3.12), dependencies installed from `backend/requirements.txt`, database connection configured in `backend/.env`, and the test database user granted the needed permissions.

## Backend commands (from `backend/`)

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
python manage.py test --keepdb
```

`--keepdb` reuses the test database to accelerate repeated runs. `-v 2` prints individual test names and results; use it for diagnosing failures.

### Focused test suites

```powershell
python manage.py test tests.test_auth_api tests.test_cors_security -v 2 --keepdb
python manage.py test tests.test_tasks_api tests.test_task_discovery tests.test_category_management -v 2 --keepdb
python manage.py test tests.test_offers -v 2 --keepdb
python manage.py test tests.test_worker_service_area tests.test_worker_service_neighborhoods -v 2 --keepdb
python manage.py test tests.test_worker_statistics tests.test_api_schema -v 2 --keepdb
```

The last two commands require the **new** neighborhood/statistics modules to exist in the current branch; they are not present in the earlier uploaded backend snapshot. Do not assume the suite is available on every branch.

### OpenAPI validation

```powershell
python manage.py spectacular --file "VAKA Platform API.yaml" --validate
```

Review schema-generation warnings and compare new routes with expected `config/urls.py` and app URL patterns. The existing official checked-in artifact is `backend/VAKA Platform API.yaml`; update it after schema changes.

## Frontend commands (from `frontend/`)

```powershell
npm install
npm run lint
npm run build
npm run dev
```

The frontend package scripts were verified in the supplied frontend archive. The build includes Next.js/TypeScript checks; no claim is made that full automated frontend unit/E2E coverage exists.

## Manual API smoke test

1. `GET /api/health/` returns a healthy application response.
2. Register/login using a local test account; obtain a fresh JWT access token.
3. Create a task with a **different employer account** using `POST /api/tasks/`; assert `201` and `status: DRAFT`.
4. Publish that task with the employer token using `POST /api/tasks/{task_id}/publish/`; assert `200` and `status: OPEN`.
5. Sign in as a **separate approved executor** and call `GET /api/discovery/tasks/` without filters. Confirm the task appears only if its deadlines and other visibility conditions remain valid.
6. Submit a bid as the executor; check employer-side bid visibility with an employer token.
7. Exercise worker skill, service-area, neighborhood and statistics endpoints on a branch that includes them.

**HTTP interpretation:** `401` means login token is missing or invalid; `403` means permissions/eligibility fail; `200` with an empty discovery `results` array means no matching visible tasks. Do not paste live JWTs into PRs, chat screenshots or test reports.

## Regression cases to cover

- Authentication: missing token, invalid/expired token, password/OTP rate limits, Basic authentication rejected if disabled.
- Roles: a worker cannot create employer tasks unless also granted employer role; users cannot read private records owned by another user.
- Tasks: valid draft, invalid input, only owner can publish, publish once, status history, future/expired deadlines, multiple ordered locations.
- Discovery: hides draft, cancelled and expired tasks; public listing does not identify callers; filters by category, location and radius; avoids leaking private coordinates.
- Bids: eligible executor, one bid per task/executor, employer ownership, bid updates.
- Coverage: citywide flag, name duplication, city change, unowned-neighborhood deletion.
- API schema: paths and response structures match the implementation.

## Test result reporting

For each pull request, record the actual command, run date, total tests and failures. Do **not** tick a passed box unless it passed on the current branch.

```markdown
### Test evidence
- [ ] `python manage.py check`
- [ ] `python manage.py makemigrations --check --dry-run`
- [ ] `python manage.py test --keepdb`
- [ ] `npm run lint`
- [ ] `npm run build`
- [ ] OpenAPI schema reviewed
```

An earlier 355-test report contained failures. The Sprint 4 baseline CI passed 634 tests; see the Sprint 4 evidence below. Retest the documentation branch before merging.

## Sprint 4 — Regression checks and technical evidence

The baseline main CI run on 10 December 2026 passed 634 Django tests, frontend lint/build, image publication and VPS deployment checks. See [verified test report](evidence/sprint-4/test-report.md). This is historical evidence, not proof that the new documentation branch has passed.

```powershell
python manage.py test tests.test_execution_start_api tests.test_executor_workspace tests.test_employer_task_monitoring tests.test_expense_claims tests.test_dispute_settlement --keepdb
python manage.py test tests.test_api_schema tests.test_sprint4_schema_examples --keepdb
python manage.py spectacular --file "VAKA Platform API.yaml" --validate
python manage.py test --keepdb
```

Record the new run results. Verify state/role guards, receipt cap/reimbursement, all three strategy allocations, idempotent retries and rejection of conflicting requests, ledger reconciliation, private evidence, schema examples and binary media types. Save actual screenshots and demo recording in [Sprint 4 evidence](evidence/sprint-4/README.md). Separate staging verification from the historical production deploy result.

## Data hygiene

Use synthetic test users, disposable test passwords and the automatically managed test database. Never run destructive cleanup against a production database. Avoid checking in `.env`, JWT access/refresh tokens, real user addresses or private identity documents.
