"""API consumer tests. Only the published schema and HTTP responses are inputs."""

import os
import re
from pathlib import Path
from uuid import uuid4

import pytest
import requests
import yaml


HERE = Path(__file__).resolve().parent
SCHEMA = HERE.parent / "VAKA Platform API.yaml"
PUBLIC_CASES = [
    ("GET", "/api/health/", 200, "health"),
    ("GET", "/api/skills/", 200, "list"),
    ("GET", "/api/task-categories/", 200, "list"),
    ("GET", "/api/profiles/", 200, "page"),
    ("GET", "/api/discovery/tasks/", 200, "page"),
    ("GET", "/api/landing/stats/", 200, "stats"),
    ("GET", "/api/skills/?category_id=invalid", 400, "validation"),
    ("GET", "/api/discovery/tasks/?min_budget=-1", 400, "validation"),
    ("POST", "/api/landing/recommendations/", 400, "validation"),
    ("POST", "/api/auth/token/verify/", 400, "validation"),
    ("POST", "/api/auth/token/refresh/", 400, "validation"),
    ("GET", "/api/discovery/tasks/{task_id}/", 404, "missing"),
    ("GET", "/api/profiles/{profile_id}/", 404, "missing"),
    ("GET", "/api/task-categories/{category_id}/subcategories/", 404, "missing"),
    ("GET", "/api/task-categories/{category_id}/tasks/", 404, "missing"),
    ("GET", "/api/users/{user_id}/reviews/", 404, "missing"),
    ("GET", "/api/task-categories/", 500, "outage"),
]


def protected_cases():
    for line in (HERE / "protected_operations.txt").read_text().splitlines():
        if line and not line.startswith("#"):
            path, *methods = line.split()
            for method in methods:
                yield method, path, 401, "anonymous"


CASES = [*protected_cases(), *PUBLIC_CASES]


def test_operation_coverage():
    schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    methods = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    documented = {
        (method.upper(), path)
        for path, item in schema["paths"].items()
        for method in methods.intersection(item)
    }
    covered = {(method, path.split("?")[0]) for method, path, _, _ in CASES}
    assert not covered - documented, f"Stale test operations: {covered - documented}"
    print(f"HTTP operations with cases: {len(covered)}/{len(documented)} "
          f"({len(covered) / len(documented):.1%})")
    assert len(covered) * 100 >= len(documented) * 70


@pytest.fixture(scope="module")
def client():
    with requests.Session() as session:
        # Keep anonymous requests independent of local .netrc credentials.
        session.trust_env = False
        session.headers["Accept"] = "application/json"
        yield session


@pytest.mark.parametrize(
    "method,path,status,scenario", CASES,
    ids=[f"{method} {path} -> {status}" for method, path, status, _ in CASES],
)
def test_http_contract(client, method, path, status, scenario):
    target = "VAKA_FAULT_BASE_URL" if scenario == "outage" else "VAKA_BASE_URL"
    assert os.getenv(target), f"Set {target} or use run_local.py"
    url = os.environ[target].rstrip("/") + re.sub(r"\{\w+\}", lambda _: str(uuid4()), path)
    client.cookies.clear()
    response = client.request(method, url, json={} if method in {"POST", "PATCH", "PUT"} else None,
                              timeout=10, allow_redirects=False)
    assert response.status_code == status
    assert response.headers["Content-Type"].split(";")[0] == "application/json"
    body = response.json()

    if scenario == "health":
        assert body == {"status": "ok"}
    elif scenario == "list":
        assert isinstance(body, list)
    elif scenario == "page":
        assert isinstance(body["results"], list)
        assert body["count"] >= len(body["results"])
    elif scenario == "stats":
        assert body["period"] == "ALL_TIME"
        for key in ("specialists_count", "published_tasks_count", "collaborations_count"):
            assert isinstance(body[key], int) and body[key] >= 0
    elif scenario == "outage":
        assert body == {"error": {"code": "internal_server_error",
                                  "message": "An unexpected server error occurred.", "details": []}}
    else:
        error = body["error"]
        assert isinstance(error["message"], str) and error["message"]
        assert isinstance(error["details"], list)
        if scenario == "anonymous":
            assert method in {m.strip() for m in response.headers["Allow"].split(",")}
            assert response.headers["WWW-Authenticate"].split()[0].lower() == "bearer"
            assert error["code"] == "not_authenticated"
        elif scenario == "missing":
            assert error["code"] == "not_found"
        else:
            assert error["code"] in {"invalid", "validation_error"}
            assert error["details"]
