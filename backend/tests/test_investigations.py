"""Investigation CRUD, validation, listing/filtering, updates and status transitions."""

import re
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from tests.investigation_helpers import archive, create_investigation, set_status

REFERENCE_PATTERN = re.compile(r"^DF-\d{4}-\d{4}$")


# --- Creation -----------------------------------------------------------------------------


def test_create_investigation(api: TestClient, investigator: User) -> None:
    body = create_investigation(api)

    assert REFERENCE_PATTERN.match(body["case_reference"])
    assert body["case_reference"].startswith(f"DF-{datetime.now().year}-")
    assert body["title"] == "Suspected confidential file download"
    assert body["description"] == "Synthetic demo case."
    assert body["investigation_type"] == "data_exfiltration"
    assert body["priority"] == "high"
    assert body["status"] == "open"
    assert body["owner"] == {"id": str(investigator.id), "display_name": "Ana Investigator"}
    assert body["is_archived"] is False
    assert body["created_at"] == body["updated_at"]
    assert body["created_at"].endswith(("Z", "+00:00"))
    assert body["allowed_status_transitions"] == ["in_progress", "on_hold", "closed"]
    assert body["permissions"] == {
        "can_edit": True,
        "can_change_status": True,
        "can_archive": False,
        "can_restore": False,
        "can_delete": False,
    }


def test_create_defaults_priority_to_medium(api: TestClient) -> None:
    response = api.post(
        "/api/investigations", json={"title": "Minimal case", "investigation_type": "other"}
    )

    assert response.status_code == 201
    assert response.json()["priority"] == "medium"
    assert response.json()["description"] == ""


def test_case_references_are_sequential(api: TestClient) -> None:
    refs = [create_investigation(api)["case_reference"] for _ in range(3)]

    numbers = [int(ref.rsplit("-", 1)[1]) for ref in refs]
    assert numbers == [numbers[0], numbers[0] + 1, numbers[0] + 2]


def test_create_is_audited(api: TestClient, db: Session, investigator: User) -> None:
    body = create_investigation(api)

    entry = db.scalars(select(AuditLog).where(AuditLog.action == "investigation.created")).one()
    assert entry.actor_id == investigator.id
    assert str(entry.investigation_id) == body["id"]
    assert entry.details["case_reference"] == body["case_reference"]


def test_title_and_description_are_trimmed(api: TestClient) -> None:
    body = create_investigation(api, title="   Padded title   ", description="  notes \n")

    assert body["title"] == "Padded title"
    assert body["description"] == "notes"


# --- Validation ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"investigation_type": "other"}, "title"),
        ({"title": "ab", "investigation_type": "other"}, "title"),
        ({"title": "   ", "investigation_type": "other"}, "title"),
        ({"title": "x" * 201, "investigation_type": "other"}, "title"),
        ({"title": "Line\nbreak", "investigation_type": "other"}, "title"),
        ({"title": "Null\x00byte", "investigation_type": "other"}, "title"),
        ({"title": "Valid title"}, "investigation_type"),
        ({"title": "Valid title", "investigation_type": "espionage"}, "investigation_type"),
        ({"title": "Valid title", "investigation_type": "other", "priority": "urgent"}, "priority"),
        (
            {"title": "Valid title", "investigation_type": "other", "description": "x" * 10_001},
            "description",
        ),
        (
            {"title": "Valid title", "investigation_type": "other", "description": "bell\x07"},
            "description",
        ),
    ],
)
def test_create_validation_failures(
    api: TestClient, payload: dict[str, object], field: str
) -> None:
    response = api.post("/api/investigations", json=payload)

    assert response.status_code == 422
    locations = [error["loc"] for error in response.json()["detail"]]
    assert any(field in loc for loc in locations), locations


@pytest.mark.parametrize(
    "forbidden",
    [
        {"owner_id": "00000000-0000-0000-0000-000000000001"},
        {"status": "closed"},
        {"case_reference": "DF-1999-0001"},
        {"created_at": "2020-01-01T00:00:00Z"},
    ],
)
def test_create_rejects_server_controlled_fields(
    api: TestClient, forbidden: dict[str, str]
) -> None:
    payload = {"title": "Valid title", "investigation_type": "other", **forbidden}

    response = api.post("/api/investigations", json=payload)

    assert response.status_code == 422


def test_create_rejects_non_object_body(api: TestClient) -> None:
    assert api.post("/api/investigations", json=["not", "an", "object"]).status_code == 422


def test_malformed_id_is_rejected(api: TestClient) -> None:
    assert api.get("/api/investigations/not-a-uuid").status_code == 422


def test_unknown_id_is_not_found(api: TestClient) -> None:
    response = api.get("/api/investigations/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json() == {"detail": "Investigation not found.", "code": "not_found"}


# --- Listing and filtering ----------------------------------------------------------------


@pytest.fixture
def seeded(api: TestClient) -> dict[str, dict[str, object]]:
    cases = {
        "exfil": create_investigation(
            api,
            title="Payroll export to USB",
            investigation_type="data_exfiltration",
            description="Removable media",
        ),
        "malware": create_investigation(
            api,
            title="Ransomware on file server",
            investigation_type="malware",
            priority="critical",
            description="Encrypted shares",
        ),
        "access": create_investigation(
            api,
            title="VPN login from new country",
            investigation_type="unauthorized_access",
            priority="low",
            description="Contains 100% synthetic data_set markers",
        ),
    }
    set_status(api, str(cases["malware"]["id"]), "in_progress")
    return cases


def _titles(response: object) -> set[str]:
    return {item["title"] for item in response.json()["items"]}  # type: ignore[attr-defined]


def test_list_returns_own_investigations(api: TestClient, seeded: dict[str, dict]) -> None:
    response = api.get("/api/investigations")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert len(body["items"]) == 3
    assert "description" not in body["items"][0]


def test_list_is_ordered_by_most_recently_updated(api: TestClient, seeded: dict[str, dict]) -> None:
    items = api.get("/api/investigations").json()["items"]

    assert items[0]["title"] == "Ransomware on file server"  # updated last


def test_filter_by_status(api: TestClient, seeded: dict[str, dict]) -> None:
    assert _titles(api.get("/api/investigations?status=in_progress")) == {
        "Ransomware on file server"
    }
    assert len(_titles(api.get("/api/investigations?status=open&status=in_progress"))) == 3


def test_filter_by_priority(api: TestClient, seeded: dict[str, dict]) -> None:
    assert _titles(api.get("/api/investigations?priority=critical&priority=low")) == {
        "Ransomware on file server",
        "VPN login from new country",
    }


def test_filter_by_type(api: TestClient, seeded: dict[str, dict]) -> None:
    assert _titles(api.get("/api/investigations?investigation_type=malware")) == {
        "Ransomware on file server"
    }


def test_combined_filters(api: TestClient, seeded: dict[str, dict]) -> None:
    response = api.get("/api/investigations?status=open&priority=critical")
    assert response.json()["total"] == 0


def test_search_matches_title_reference_and_description(
    api: TestClient, seeded: dict[str, dict]
) -> None:
    assert _titles(api.get("/api/investigations?q=payroll")) == {"Payroll export to USB"}
    reference = seeded["malware"]["case_reference"]
    assert _titles(api.get(f"/api/investigations?q={reference}")) == {"Ransomware on file server"}
    assert _titles(api.get("/api/investigations?q=synthetic")) == {"VPN login from new country"}


def test_search_treats_wildcards_literally(api: TestClient, seeded: dict[str, dict]) -> None:
    assert _titles(api.get("/api/investigations", params={"q": "100%"})) == {
        "VPN login from new country"
    }
    assert _titles(api.get("/api/investigations", params={"q": "data_set"})) == {
        "VPN login from new country"
    }
    # Unescaped, "%payroll%" would match "Payroll export to USB"; literally it matches nothing.
    assert api.get("/api/investigations", params={"q": "%payroll%"}).json()["total"] == 0
    assert api.get("/api/investigations", params={"q": "_"}).json()["total"] == 1


def test_invalid_filter_values_are_rejected(api: TestClient) -> None:
    assert api.get("/api/investigations?status=deleted").status_code == 422
    assert api.get("/api/investigations?priority=urgent").status_code == 422
    assert api.get("/api/investigations?limit=0").status_code == 422
    assert api.get("/api/investigations?limit=101").status_code == 422
    assert api.get("/api/investigations?sort=title; DROP TABLE").status_code == 422
    assert api.get("/api/investigations", params={"q": "x" * 201}).status_code == 422


def test_pagination(api: TestClient, seeded: dict[str, dict]) -> None:
    first = api.get("/api/investigations?limit=2&offset=0").json()
    second = api.get("/api/investigations?limit=2&offset=2").json()

    assert first["total"] == second["total"] == 3
    assert len(first["items"]) == 2
    assert len(second["items"]) == 1
    assert {i["id"] for i in first["items"]}.isdisjoint({i["id"] for i in second["items"]})


def test_sort_by_reference(api: TestClient, seeded: dict[str, dict]) -> None:
    refs = [
        i["case_reference"]
        for i in api.get("/api/investigations?sort=reference_asc").json()["items"]
    ]
    assert refs == sorted(refs)


def test_archived_investigations_hidden_by_default(
    api: TestClient, seeded: dict[str, dict]
) -> None:
    archive(api, str(seeded["exfil"]["id"]))

    assert "Payroll export to USB" not in _titles(api.get("/api/investigations"))
    assert _titles(api.get("/api/investigations?archived=only")) == {"Payroll export to USB"}
    assert len(_titles(api.get("/api/investigations?archived=include"))) == 3


def test_stats(api: TestClient, seeded: dict[str, dict]) -> None:
    archive(api, str(seeded["exfil"]["id"]))

    stats = api.get("/api/investigations/stats").json()

    assert stats["total_active"] == 2
    assert stats["archived"] == 1
    assert stats["by_status"] == {"open": 1, "in_progress": 1, "on_hold": 0, "closed": 0}
    assert stats["by_priority"] == {"low": 1, "medium": 0, "high": 0, "critical": 1}


# --- Updating -----------------------------------------------------------------------------


def test_update_fields(api: TestClient) -> None:
    created = create_investigation(api)

    response = api.patch(
        f"/api/investigations/{created['id']}",
        json={"title": "Renamed case", "priority": "critical", "description": "More context"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Renamed case"
    assert body["priority"] == "critical"
    assert body["description"] == "More context"
    assert body["investigation_type"] == "data_exfiltration"  # untouched
    assert body["case_reference"] == created["case_reference"]  # immutable
    assert body["updated_at"] > created["updated_at"]
    assert body["created_at"] == created["created_at"]


def test_update_records_field_changes_in_audit(api: TestClient, db: Session) -> None:
    created = create_investigation(api)
    api.patch(f"/api/investigations/{created['id']}", json={"priority": "low"})

    entry = db.scalars(select(AuditLog).where(AuditLog.action == "investigation.updated")).one()
    assert entry.details == {"changes": {"priority": {"from": "high", "to": "low"}}}


def test_noop_update_changes_nothing(api: TestClient, db: Session) -> None:
    created = create_investigation(api)

    response = api.patch(f"/api/investigations/{created['id']}", json={"priority": "high"})

    assert response.status_code == 200
    assert response.json()["updated_at"] == created["updated_at"]
    actions = db.scalars(select(AuditLog.action)).all()
    assert "investigation.updated" not in actions


@pytest.mark.parametrize(
    "payload",
    [
        {"title": None},
        {"priority": None},
        {"title": "no"},
        {"status": "archived"},
        {"owner_id": "00000000-0000-0000-0000-000000000001"},
        {"case_reference": "DF-2000-0001"},
    ],
)
def test_update_validation_failures(api: TestClient, payload: dict[str, object]) -> None:
    created = create_investigation(api)

    response = api.patch(f"/api/investigations/{created['id']}", json=payload)

    assert response.status_code == 422


# --- Status transitions -------------------------------------------------------------------


def test_valid_status_lifecycle(api: TestClient, db: Session) -> None:
    created = create_investigation(api)
    case_id = created["id"]

    body = set_status(api, case_id, "in_progress")
    assert body["allowed_status_transitions"] == ["on_hold", "closed"]
    body = set_status(api, case_id, "on_hold")
    assert body["allowed_status_transitions"] == ["in_progress", "closed"]
    body = set_status(api, case_id, "in_progress", "closed")
    assert body["status"] == "closed"
    assert body["allowed_status_transitions"] == ["in_progress"]
    assert body["permissions"]["can_edit"] is False
    assert body["permissions"]["can_archive"] is True
    body = set_status(api, case_id, "in_progress")  # reopen
    assert body["status"] == "in_progress"

    entries = db.scalars(
        select(AuditLog)
        .where(AuditLog.action == "investigation.status_changed")
        .order_by(AuditLog.occurred_at)
    ).all()
    assert [(e.details["from"], e.details["to"]) for e in entries] == [
        ("open", "in_progress"),
        ("in_progress", "on_hold"),
        ("on_hold", "in_progress"),
        ("in_progress", "closed"),
        ("closed", "in_progress"),
    ]


@pytest.mark.parametrize(
    ("path", "target"),
    [
        (["in_progress"], "open"),
        (["closed"], "open"),
        (["closed"], "on_hold"),
        (["on_hold"], "open"),
    ],
)
def test_invalid_status_transitions_are_rejected(
    api: TestClient, path: list[str], target: str
) -> None:
    created = create_investigation(api)
    set_status(api, created["id"], *path)

    response = api.patch(f"/api/investigations/{created['id']}", json={"status": target})

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_status_transition"
    assert api.get(f"/api/investigations/{created['id']}").json()["status"] == path[-1]


def test_closed_investigation_is_read_only(api: TestClient) -> None:
    created = create_investigation(api)
    set_status(api, created["id"], "closed")

    response = api.patch(f"/api/investigations/{created['id']}", json={"title": "Changed later"})

    assert response.status_code == 409
    assert response.json()["code"] == "investigation_closed"


def test_reopen_and_edit_in_one_request(api: TestClient) -> None:
    created = create_investigation(api)
    set_status(api, created["id"], "closed")

    response = api.patch(
        f"/api/investigations/{created['id']}",
        json={"status": "in_progress", "title": "Reopened with new title"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Reopened with new title"


def test_edit_and_close_in_one_request(api: TestClient) -> None:
    created = create_investigation(api)

    response = api.patch(
        f"/api/investigations/{created['id']}", json={"status": "closed", "priority": "low"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "closed"
    assert response.json()["priority"] == "low"
