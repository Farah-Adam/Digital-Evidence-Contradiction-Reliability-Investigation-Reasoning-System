from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError
from app.models import AuditLog, User, UserSession
from app.models.types import utc_now
from app.services.users import create_user
from tests.conftest import TEST_PASSWORD, ClientFactory, UserFactory


def _login(client: TestClient, email: str, password: str = TEST_PASSWORD) -> object:
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_sets_hardened_session_cookie(client_for: ClientFactory, investigator: User) -> None:
    client = client_for(None)

    response = client.post(
        "/api/auth/login", json={"email": investigator.email, "password": TEST_PASSWORD}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == investigator.email
    assert body["role"] == "investigator"
    assert "password" not in response.text
    assert "password_hash" not in body
    cookie = response.headers["set-cookie"]
    assert "dcris_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api" in cookie


def test_login_is_case_insensitive_on_email(client_for: ClientFactory, investigator: User) -> None:
    client = client_for(None)
    response = client.post(
        "/api/auth/login",
        json={"email": f"  {investigator.email.upper()} ", "password": TEST_PASSWORD},
    )
    assert response.status_code == 200


def test_me_returns_current_user(api: TestClient, investigator: User) -> None:
    response = api.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["id"] == str(investigator.id)


def test_me_requires_authentication(client_for: ClientFactory) -> None:
    response = client_for(None).get("/api/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required.", "code": "not_authenticated"}


@pytest.mark.parametrize("scenario", ["wrong_password", "unknown_email", "inactive_account"])
def test_failed_logins_share_one_generic_error(
    client_for: ClientFactory, make_user: UserFactory, scenario: str
) -> None:
    active = make_user()
    inactive = make_user(active=False)
    email, password = {
        "wrong_password": (active.email, "not the right password"),
        "unknown_email": ("nobody@example.test", TEST_PASSWORD),
        "inactive_account": (inactive.email, TEST_PASSWORD),
    }[scenario]

    response = client_for(None).post("/api/auth/login", json={"email": email, "password": password})

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid email or password.",
        "code": "invalid_credentials",
    }
    assert "set-cookie" not in response.headers


def test_failed_login_is_audited(client_for: ClientFactory, db: Session) -> None:
    client_for(None).post(
        "/api/auth/login", json={"email": "Intruder@Example.test", "password": "guess"}
    )

    entry = db.scalars(select(AuditLog).where(AuditLog.action == "auth.login_failed")).one()
    assert entry.actor_id is None
    assert entry.details == {"email": "intruder@example.test"}


def test_login_rejects_unknown_fields(client_for: ClientFactory, investigator: User) -> None:
    response = client_for(None).post(
        "/api/auth/login",
        json={"email": investigator.email, "password": TEST_PASSWORD, "role": "admin"},
    )
    assert response.status_code == 422


def test_logout_revokes_the_session(api: TestClient) -> None:
    session_cookie = api.cookies.get("dcris_session")
    assert session_cookie

    assert api.post("/api/auth/logout").status_code == 204
    # Even if the client replays the old token, the server no longer accepts it.
    api.cookies.set("dcris_session", session_cookie, path="/api")
    assert api.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(api: TestClient, db: Session) -> None:
    session = db.scalars(select(UserSession)).one()
    session.expires_at = utc_now() - timedelta(seconds=1)
    db.commit()

    assert api.get("/api/auth/me").status_code == 401


def test_deactivated_user_loses_access_immediately(
    api: TestClient, db: Session, investigator: User
) -> None:
    db.get_one(User, investigator.id).is_active = False
    db.commit()

    assert api.get("/api/auth/me").status_code == 401


def test_forged_session_token_is_rejected(client_for: ClientFactory) -> None:
    client = client_for(None)
    client.cookies.set("dcris_session", "forged-token", path="/api")

    assert client.get("/api/auth/me").status_code == 401


def test_session_token_is_stored_only_as_a_hash(api: TestClient, db: Session) -> None:
    token = api.cookies.get("dcris_session")
    stored = db.scalars(select(UserSession)).one()

    assert token
    assert stored.token_hash != token
    assert len(stored.token_hash) == 64


def test_cross_site_write_is_refused(api: TestClient) -> None:
    response = api.post(
        "/api/investigations",
        json={"title": "CSRF attempt", "investigation_type": "other"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "csrf_rejected"

    response = api.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403


def test_same_origin_write_is_allowed(api: TestClient) -> None:
    response = api.post(
        "/api/investigations",
        json={"title": "Legitimate case", "investigation_type": "other"},
        headers={"Origin": "http://localhost:5173", "Sec-Fetch-Site": "same-origin"},
    )
    assert response.status_code == 201


def test_create_user_rejects_duplicates_and_weak_passwords(db: Session) -> None:
    create_user(db, email="dup@example.test", display_name="A", password=TEST_PASSWORD)

    with pytest.raises(ConflictError):
        create_user(db, email="DUP@example.test", display_name="B", password=TEST_PASSWORD)
    with pytest.raises(DomainError):
        create_user(db, email="weak@example.test", display_name="C", password="short")  # noqa: S106
    with pytest.raises(DomainError):
        create_user(db, email="not-an-email", display_name="D", password=TEST_PASSWORD)
