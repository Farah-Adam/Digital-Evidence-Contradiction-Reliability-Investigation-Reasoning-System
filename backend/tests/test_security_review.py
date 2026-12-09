"""Cross-cutting security checks over the whole API surface (final security review)."""

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import ClientFactory

PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/health/ready"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
}
DUMMY_ID = "00000000-0000-0000-0000-000000000000"


def _routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every documented API operation (the OpenAPI schema lists all included routers)."""
    found = []
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            if method.upper() not in {"HEAD", "OPTIONS"}:
                found.append((method.upper(), path))
    return sorted(found)


def test_every_non_public_endpoint_requires_authentication(
    db_app: FastAPI, client_for: ClientFactory
) -> None:
    anonymous = client_for(None)
    routes = _routes(db_app)
    assert len(routes) > 40  # guards against the enumeration silently finding nothing

    unprotected = []
    for method, path in routes:
        if (method, path) in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", DUMMY_ID, path)
        response = anonymous.request(method, url, json={})
        if response.status_code != 401:
            unprotected.append((method, path, response.status_code))
    assert unprotected == []


def test_public_endpoints_are_only_health_and_session(db_app: FastAPI) -> None:
    assert {
        r for r in _routes(db_app) if r[0] == "GET" and r[1].startswith("/api/health")
    } <= PUBLIC


def test_error_responses_do_not_leak_internals(api: TestClient) -> None:
    for url in (
        f"/api/evidence/{DUMMY_ID}",
        f"/api/findings/{DUMMY_ID}",
        "/api/investigations/not-a-uuid",
    ):
        text = api.get(url).text
        assert "Traceback" not in text
        assert "sqlalchemy" not in text.lower()
        assert "SELECT" not in text


def test_password_hashes_never_appear_in_responses(api: TestClient) -> None:
    for url in ("/api/auth/me", "/api/investigations"):
        assert "scrypt$" not in api.get(url).text
