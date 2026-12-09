"""Authorization, IDOR/BOLA protection, and archive/delete safeguards."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Investigation, User
from tests.conftest import ClientFactory
from tests.investigation_helpers import archive, create_investigation, set_status

SOME_ID = "00000000-0000-0000-0000-000000000000"

ENDPOINTS = [
    ("GET", "/api/investigations", None),
    ("GET", "/api/investigations/stats", None),
    ("POST", "/api/investigations", {"title": "Valid title", "investigation_type": "other"}),
    ("GET", f"/api/investigations/{SOME_ID}", None),
    ("PATCH", f"/api/investigations/{SOME_ID}", {"title": "Valid title"}),
    ("POST", f"/api/investigations/{SOME_ID}/archive", None),
    ("POST", f"/api/investigations/{SOME_ID}/restore", None),
    ("DELETE", f"/api/investigations/{SOME_ID}?confirm_reference=X", None),
    ("GET", f"/api/investigations/{SOME_ID}/audit", None),
]


@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
def test_every_investigation_endpoint_requires_authentication(
    client_for: ClientFactory, method: str, url: str, body: dict[str, str] | None
) -> None:
    response = client_for(None).request(method, url, json=body)

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


# --- Cross-user access (IDOR / BOLA) --------------------------------------------------------


@pytest.fixture
def victim_case(client_for: ClientFactory, other_investigator: User) -> dict[str, str]:
    """An investigation owned by someone other than the signed-in investigator."""
    return create_investigation(
        client_for(other_investigator), title="Ben's confidential case", description="secret"
    )


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"title": "Hijacked title"}),
        ("PATCH", "", {"status": "closed"}),
        ("POST", "/archive", None),
        ("POST", "/restore", None),
        ("DELETE", "?confirm_reference=whatever", None),
        ("GET", "/audit", None),
    ],
)
def test_investigator_cannot_touch_another_users_investigation(
    api: TestClient,
    victim_case: dict[str, str],
    db: Session,
    method: str,
    suffix: str,
    body: dict[str, str] | None,
) -> None:
    response = api.request(method, f"/api/investigations/{victim_case['id']}{suffix}", json=body)

    # 404, not 403: the existence of other users' cases is not disclosed.
    assert response.status_code == 404
    assert response.json() == {"detail": "Investigation not found.", "code": "not_found"}
    assert "Ben's confidential case" not in response.text

    stored = db.get_one(Investigation, uuid.UUID(victim_case["id"]))
    db.refresh(stored)
    assert stored.title == "Ben's confidential case"
    assert stored.status == "open"
    assert stored.archived_at is None


def test_other_users_investigations_are_absent_from_lists_and_stats(
    api: TestClient, victim_case: dict[str, str]
) -> None:
    create_investigation(api, title="My own case")

    listing = api.get("/api/investigations?archived=include").json()
    assert [item["title"] for item in listing["items"]] == ["My own case"]
    assert listing["total"] == 1
    assert api.get("/api/investigations", params={"q": "confidential"}).json()["total"] == 0
    assert api.get("/api/investigations/stats").json()["total_active"] == 1


def test_owner_cannot_be_reassigned_by_client(
    api: TestClient, investigator: User, other_investigator: User
) -> None:
    created = create_investigation(api)

    response = api.patch(
        f"/api/investigations/{created['id']}", json={"owner_id": str(other_investigator.id)}
    )

    assert response.status_code == 422
    assert api.get(f"/api/investigations/{created['id']}").json()["owner"]["id"] == str(
        investigator.id
    )


def test_admin_can_view_and_manage_all_investigations(
    client_for: ClientFactory, admin: User, victim_case: dict[str, str], db: Session
) -> None:
    lead = client_for(admin)

    assert lead.get("/api/investigations").json()["total"] == 1
    assert lead.get(f"/api/investigations/{victim_case['id']}").status_code == 200
    response = lead.patch(f"/api/investigations/{victim_case['id']}", json={"priority": "low"})
    assert response.status_code == 200
    # Ownership is unchanged; the audit trail names the admin as the actor.
    assert response.json()["owner"]["display_name"] == "Ben Investigator"
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "investigation.updated")).one()
    assert entry.actor_id == admin.id


def test_audit_history_is_scoped_and_ordered(api: TestClient, investigator: User) -> None:
    created = create_investigation(api)
    set_status(api, created["id"], "in_progress")

    entries = api.get(f"/api/investigations/{created['id']}/audit").json()

    assert [e["action"] for e in entries] == [
        "investigation.status_changed",
        "investigation.created",
    ]
    assert entries[0]["actor"] == {"id": str(investigator.id), "display_name": "Ana Investigator"}


# --- Archive / restore ----------------------------------------------------------------------


def test_only_closed_investigations_can_be_archived(api: TestClient) -> None:
    created = create_investigation(api)

    response = api.post(f"/api/investigations/{created['id']}/archive")

    assert response.status_code == 409
    assert response.json()["code"] == "investigation_not_closed"


def test_archive_and_restore(api: TestClient, db: Session) -> None:
    created = create_investigation(api)

    archived = archive(api, created["id"])
    assert archived["is_archived"] is True
    assert archived["archived_at"] is not None
    assert archived["allowed_status_transitions"] == []
    assert archived["permissions"]["can_restore"] is True
    assert archived["permissions"]["can_delete"] is False  # not an admin
    assert api.post(f"/api/investigations/{created['id']}/archive").status_code == 409

    restored = api.post(f"/api/investigations/{created['id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["is_archived"] is False
    assert restored.json()["status"] == "closed"
    assert api.post(f"/api/investigations/{created['id']}/restore").status_code == 409

    actions = set(db.scalars(select(AuditLog.action)).all())
    assert {"investigation.archived", "investigation.restored"} <= actions


@pytest.mark.parametrize("payload", [{"title": "Edit while archived"}, {"status": "in_progress"}])
def test_archived_investigation_is_read_only(api: TestClient, payload: dict[str, str]) -> None:
    created = create_investigation(api)
    archive(api, created["id"])

    response = api.patch(f"/api/investigations/{created['id']}", json=payload)

    assert response.status_code == 409
    assert response.json()["code"] == "investigation_archived"


# --- Permanent deletion safeguards ----------------------------------------------------------


def test_investigator_cannot_delete_even_own_archived_investigation(api: TestClient) -> None:
    created = create_investigation(api)
    archive(api, created["id"])

    response = api.delete(
        f"/api/investigations/{created['id']}",
        params={"confirm_reference": created["case_reference"]},
    )

    assert response.status_code == 403
    assert api.get(f"/api/investigations/{created['id']}").status_code == 200


def test_admin_cannot_delete_unarchived_investigation(
    client_for: ClientFactory, admin: User
) -> None:
    lead = client_for(admin)
    created = create_investigation(lead)

    response = lead.delete(
        f"/api/investigations/{created['id']}",
        params={"confirm_reference": created["case_reference"]},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "investigation_not_archived"


def test_delete_requires_matching_confirmation(client_for: ClientFactory, admin: User) -> None:
    lead = client_for(admin)
    created = create_investigation(lead)
    archive(lead, created["id"])

    wrong = lead.delete(
        f"/api/investigations/{created['id']}", params={"confirm_reference": "DF-0000-0000"}
    )
    missing = lead.delete(f"/api/investigations/{created['id']}")

    assert wrong.status_code == 409
    assert wrong.json()["code"] == "confirmation_mismatch"
    assert missing.status_code == 422
    assert lead.get(f"/api/investigations/{created['id']}").status_code == 200


def test_admin_delete_removes_case_but_keeps_audit_trail(
    client_for: ClientFactory, admin: User, db: Session
) -> None:
    lead = client_for(admin)
    created = create_investigation(lead)
    archive(lead, created["id"])

    response = lead.delete(
        f"/api/investigations/{created['id']}",
        params={"confirm_reference": created["case_reference"]},
    )

    assert response.status_code == 204
    assert lead.get(f"/api/investigations/{created['id']}").status_code == 404
    entries = db.scalars(
        select(AuditLog).where(AuditLog.investigation_id == uuid.UUID(created["id"]))
    ).all()
    actions = {e.action for e in entries}
    assert {"investigation.created", "investigation.archived", "investigation.deleted"} <= actions
    deleted = next(e for e in entries if e.action == "investigation.deleted")
    assert deleted.details["case_reference"] == created["case_reference"]
    assert deleted.actor_id == admin.id


def test_deleted_case_reference_is_never_reused(client_for: ClientFactory, admin: User) -> None:
    lead = client_for(admin)
    first = create_investigation(lead)
    archive(lead, first["id"])
    lead.delete(
        f"/api/investigations/{first['id']}",
        params={"confirm_reference": first["case_reference"]},
    )

    second = create_investigation(lead)

    assert second["case_reference"] != first["case_reference"]
    assert second["case_reference"] > first["case_reference"]
