# VAKA — Staging Deployment and CI Evidence

## Scope and verified baseline

This document complements the production deployment guide proposed in [PR #98](https://github.com/MaryamM84/VAKA-platform/pull/98). That PR is open at the reviewed baseline. It explicitly states that a separate staging deployment has not been fully established or verified. Do not confuse a successful production VPS deployment with staging acceptance.

## Current CI/CD pipeline

Source: [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml).

| Stage | Implemented behavior |
| --- | --- |
| Test and Build | PRs targeting main, pushes on configured branches, manual dispatch. Node 24, npm ci, frontend lint/build, Python 3.12, PostGIS 16-3.4, Django tests. |
| Publish | Only push/manual dispatch on main after successful tests. Backend and frontend images are tagged `latest` and with the commit SHA in GHCR. |
| Deploy | After publish, on the self-hosted `vaka-deploy` runner: pull backend/frontend images and run `docker compose up -d --no-deps backend frontend`. |
| Verification | Frontend root check on localhost port 3002 with retry; backend profile endpoint on localhost port 8002 accepts 200 or 401. This verifies responsiveness, not the complete business workflow. |

The [10 December 2026 run](https://github.com/MaryamM84/VAKA-platform/actions/runs/48592985832) was successful, including all three jobs. See [test report](evidence/sprint-4/test-report.md).

## Repository vs server configuration

The checked-in `docker-compose.yml` at the reviewed main commit uses build contexts, publishes backend/frontend ports 8000/3000 and has basic `depends_on` entries. The open production guide describes a different VPS configuration with localhost bindings 8002/3002, image pulls and health checks. The actual server Compose and Nginx files were not accessed. Reconcile these configurations before deploying or modifying infrastructure. The CI workflow does not explicitly execute migrations; review the deployed image/startup and actual migration state separately.

The repository Compose also includes a literal database password. Do not reproduce it in documentation. Move it into untracked environment/secrets configuration and rotate it if used anywhere outside a disposable environment. Do not expose the database or use production user data on staging. No credential or deployment configuration is changed by this documentation task.

## Staging setup and verification checklist (not yet executed)

- Create a distinct staging environment with its own PostgreSQL/PostGIS data, volumes, environment variables, secrets, hostnames/ports and access controls. Use approved synthetic test data only.
- Pin backend and frontend images to the same reviewed commit SHA; ensure the frontend build uses the staging API origin. Configure Django allowed hosts, CORS and CSRF trusted origins for that environment.
- Validate the **actual staging Compose file** with `docker compose config -q`; review migration readiness with `python manage.py showmigrations` and `python manage.py migrate --plan` inside the configured backend. Back up the staging DB before applying migrations; execute `migrate` using the team's approved deployment process.
- Start the environment using its own Compose configuration. Verify containers (`docker compose ps`), logs, database connectivity, `/api/health/`, `/api/schema/`, `/api/docs/` and frontend root using staging-specific URLs. A 401 from a protected endpoint alone does not establish workflow success.
- Exercise execution, employer approval, disputes and all three financial ruling strategies with test accounts and verify the resulting ledger/state invariants. Follow [demo checklist](evidence/sprint-4/demo/README.md).
- Record commit SHA, deployment date, staging URLs, test results and sanitized screenshots. Do not record passwords, tokens or real evidence files.
- Establish and test backup/restore and rollback procedures; never remove persistent volumes as part of routine rollback.

## Acceptance status

Production CI deployment: verified historical success. Independent staging: not verified. Deployment guide PR #98: pending review/merge. Do not mark staging acceptance complete until the actual environment and evidence have been verified.
