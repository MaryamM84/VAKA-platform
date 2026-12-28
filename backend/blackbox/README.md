# Backend HTTP contract tests

From `backend/`, with the project dependencies installed and a migrated local
PostgreSQL/PostGIS development database configured in `.env`, run:

```powershell
.\.venv\Scripts\python.exe blackbox\run_local.py
```

The launcher starts two temporary backend processes on loopback ports and
stops both after pytest exits. The first uses the configured database. The
second requests a randomly named, nonexistent database. The same public catalog
request must return a JSON list from the healthy instance and the generic JSON
500 response from the second. This requires no change to the running database.

Pytest prints the pass/fail summary and the operation count and writes one
JUnit case per scenario to `blackbox/results.xml`. A failed assertion, timeout,
stale operation, or coverage below 70% produces a nonzero exit status.

## Run against existing test servers

The HTTP suite can run from a separate directory or machine with just the
`blackbox/` directory, its sibling `VAKA Platform API.yaml`, Python,
`requests`, `PyYAML`, and pytest 9 installed. Supply the URL of a healthy
test backend and a second test backend configured with an unavailable database.

```powershell
$env:VAKA_BASE_URL = 'http://127.0.0.1:8000'
$env:VAKA_FAULT_BASE_URL = 'http://127.0.0.1:8001'
python -m pytest --disable-plugin-autoload -c blackbox/pytest.ini blackbox -rP --junitxml=blackbox/results.xml
```

## Scope

Coverage counts unique HTTP method and OpenAPI path pairs. Repeated scenarios
for one operation count once. The protected-operation matrix checks the method,
authentication challenge and public error body for requests without credentials.
Public cases exercise successful reads, input validation, missing records and a
backend dependency failure. Authenticated business workflows have separate
integration tests in the project.
