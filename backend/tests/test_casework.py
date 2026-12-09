"""Hypotheses, R4, notes, reports, audit chain, rate limiting, and security headers."""

import hashlib
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.rate_limit import FailureLimiter
from app.models import AuditLog, User
from app.services.audit import verify_chain
from tests.conftest import TEST_PASSWORD, ClientFactory, UserFactory
from tests.evidence_helpers import AUTH_CSV, upload
from tests.investigation_helpers import archive, create_investigation, set_status

XSS = "<script>alert('x')</script><img src=x onerror=alert(1)>"


@pytest.fixture
def workspace(api: TestClient) -> dict[str, Any]:
    case = create_investigation(api, title=f"Case {XSS}", description=f"Context {XSS}")
    first = upload(api, case["id"], AUTH_CSV, clock_uncertainty_seconds=2)
    second = upload(
        api, case["id"], AUTH_CSV, filename="auth_copy.csv", clock_uncertainty_seconds=2
    )
    event = api.get(f"/api/investigations/{case['id']}/events").json()["items"][0]
    hypothesis = api.post(
        f"/api/investigations/{case['id']}/hypotheses",
        json={
            "title": "The account downloaded the file",
            "alternative_explanations": "Shared credentials",
        },
    )
    assert hypothesis.status_code == 201, hypothesis.text
    return {
        "case": case,
        "first": first,
        "second": second,
        "event": event,
        "hypothesis": hypothesis.json(),
    }


def _link(
    api: TestClient,
    hypothesis_id: str,
    role: str,
    target_type: str,
    target_id: str,
    expected: int = 201,
) -> dict[str, Any]:
    response = api.post(
        f"/api/hypotheses/{hypothesis_id}/links",
        json={
            "role": role,
            "target_type": target_type,
            "target_id": target_id,
            "rationale": "Investigator rationale",
        },
    )
    assert response.status_code == expected, response.text
    body: dict[str, Any] = response.json()
    return body


# --- Hypotheses -----------------------------------------------------------------------------


def test_new_hypothesis_needs_evidence(workspace: dict[str, Any]) -> None:
    h = workspace["hypothesis"]
    assert h["hypothesis_reference"].endswith("-H01")
    assert h["status"] == "open"
    assert h["support"]["status"] == "needs_evidence"
    assert "does not mean false" in h["support"]["explanation"]
    assert "does not decide whether a hypothesis is true" in h["notice"]


def test_support_analysis_counts_independent_sources(
    api: TestClient, workspace: dict[str, Any]
) -> None:
    h_id = workspace["hypothesis"]["id"]
    one = _link(api, h_id, "supporting", "evidence", workspace["first"]["id"])
    assert one["support"]["status"] == "single_source"

    two = _link(api, h_id, "supporting", "evidence", workspace["second"]["id"])
    assert two["support"]["status"] == "multiple_independent_sources"
    assert two["support"]["independent_supporting_sources"] == 2

    api.post(
        f"/api/investigations/{workspace['case']['id']}/evidence-relationships",
        json={
            "source_evidence_id": workspace["second"]["id"],
            "related_evidence_id": workspace["first"]["id"],
            "relationship_type": "duplicate_of",
            "rationale": "Same export twice",
        },
    )
    after = api.get(f"/api/hypotheses/{h_id}").json()
    assert after["support"]["status"] == "dependent_sources_only"
    assert after["support"]["independent_supporting_sources"] == 1
    assert after["support"]["dependency_warnings"]


def test_links_to_events_findings_and_roles(api: TestClient, workspace: dict[str, Any]) -> None:
    h_id = workspace["hypothesis"]["id"]
    detail = _link(api, h_id, "limiting", "event", workspace["event"]["id"])
    link = detail["links"][0]
    assert link["role"] == "limiting"
    assert link["target_label"].endswith(workspace["event"]["source_record_ref"])
    assert detail["support"]["limiting_links"] == 1
    _link(api, h_id, "limiting", "event", workspace["event"]["id"], expected=409)  # duplicate

    removed = api.delete(f"/api/hypotheses/{h_id}/links/{link['id']}")
    assert removed.status_code == 200
    assert removed.json()["links"] == []


def test_links_cannot_cross_cases(
    api: TestClient, workspace: dict[str, Any], client_for: ClientFactory, other_investigator: User
) -> None:
    other = client_for(other_investigator)
    foreign_case = create_investigation(other)
    foreign = upload(other, foreign_case["id"])
    _link(api, workspace["hypothesis"]["id"], "supporting", "evidence", foreign["id"], expected=404)
    _link(api, workspace["hypothesis"]["id"], "supporting", "finding", foreign["id"], expected=404)


def test_update_keeps_revision_history(
    api: TestClient, workspace: dict[str, Any], db: Session
) -> None:
    h_id = workspace["hypothesis"]["id"]
    response = api.patch(
        f"/api/hypotheses/{h_id}",
        json={
            "status": "under_evaluation",
            "assessment": "Cloud and proxy agree.",
            "revision_note": "After proxy logs",
        },
    )
    assert response.status_code == 200
    api.patch(f"/api/hypotheses/{h_id}", json={"status": "investigator_supported"})

    detail = api.get(f"/api/hypotheses/{h_id}").json()
    assert detail["status"] == "investigator_supported"
    revisions = detail["revisions"]
    assert [r["changed_fields"] for r in revisions] == [["status"], ["assessment", "status"]]
    assert revisions[1]["snapshot"]["status"] == "open"
    assert revisions[1]["note"] == "After proxy logs"
    assert db.scalars(select(AuditLog.action).where(AuditLog.action == "hypothesis.updated")).all()


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "true"},
        {"status": "guilty"},
        {"title": None},
        {"title": "x"},
        {"verdict": "guilty"},
    ],
)
def test_hypothesis_validation(
    api: TestClient, workspace: dict[str, Any], payload: dict[str, Any]
) -> None:
    assert (
        api.patch(f"/api/hypotheses/{workspace['hypothesis']['id']}", json=payload).status_code
        == 422
    )


def test_r4_flags_unsupported_hypotheses_until_supported(
    api: TestClient, workspace: dict[str, Any]
) -> None:
    case_id = workspace["case"]["id"]
    api.post(f"/api/investigations/{case_id}/analysis")
    findings = api.get(f"/api/investigations/{case_id}/findings", params={"rule_id": "R4"}).json()[
        "items"
    ]
    assert [f["finding_type"] for f in findings] == ["unsupported_claim"]
    assert "needs evidence" in findings[0]["title"]
    detail = api.get(f"/api/findings/{findings[0]['id']}").json()
    assert detail["hypothesis_id"] == workspace["hypothesis"]["id"]
    assert "does not mean the hypothesis is false" in detail["explanation"]

    _link(api, workspace["hypothesis"]["id"], "supporting", "evidence", workspace["first"]["id"])
    run = api.post(f"/api/investigations/{case_id}/analysis").json()
    assert run["summary"]["no_longer_detected"] == 1
    assert api.get(f"/api/findings/{findings[0]['id']}").json()["still_detected"] is False


def test_hypotheses_require_an_active_case(api: TestClient, workspace: dict[str, Any]) -> None:
    case_id = workspace["case"]["id"]
    set_status(api, case_id, "closed")
    response = api.post(f"/api/investigations/{case_id}/hypotheses", json={"title": "Another idea"})
    assert response.json()["code"] == "investigation_closed"


# --- Notes ------------------------------------------------------------------------------------


def test_notes_are_append_only_and_kinded(api: TestClient, workspace: dict[str, Any]) -> None:
    case_id = workspace["case"]["id"]
    url = f"/api/investigations/{case_id}/notes"
    api.post(url, json={"kind": "observation", "body": "Proxy logs show a gap 09:15-09:45."})
    set_status(api, case_id, "closed")
    conclusion = api.post(
        url,
        json={
            "kind": "conclusion",
            "body": "Insufficient to attribute.",
            "hypothesis_id": workspace["hypothesis"]["id"],
        },
    )
    assert conclusion.status_code == 201  # conclusions may be recorded on a closed case

    notes = api.get(url).json()
    assert [n["kind"] for n in notes] == ["conclusion", "observation"]
    assert api.patch(f"{url}/{notes[0]['id']}", json={"body": "edited"}).status_code in (404, 405)
    assert api.delete(f"{url}/{notes[0]['id']}").status_code in (404, 405)
    assert api.post(url, json={"kind": "verdict", "body": "x"}).status_code == 422
    assert api.post(url, json={"kind": "observation", "body": ""}).status_code == 422

    archive(api, case_id)
    assert (
        api.post(url, json={"kind": "observation", "body": "late"}).json()["code"]
        == "investigation_archived"
    )


# --- Reports ----------------------------------------------------------------------------------


def test_report_is_versioned_hashed_and_traceable(
    api: TestClient, workspace: dict[str, Any], db: Session
) -> None:
    case_id = workspace["case"]["id"]
    # Contextual only: the hypothesis stays unsupported, so R4 yields an automated finding.
    _link(api, workspace["hypothesis"]["id"], "contextual", "event", workspace["event"]["id"])
    api.post(f"/api/investigations/{case_id}/analysis")
    api.post(
        f"/api/investigations/{case_id}/notes",
        json={"kind": "conclusion", "body": f"Conclusion {XSS}"},
    )

    first = api.post(f"/api/investigations/{case_id}/reports").json()
    second = api.post(f"/api/investigations/{case_id}/reports").json()

    assert (first["version"], second["version"]) == (1, 2)
    assert first["report_reference"].endswith("-R01")
    assert first["contents_summary"]["audit_chain_valid"] is True
    html_response = api.get(f"/api/reports/{first['id']}/html")
    html = html_response.text
    assert hashlib.sha256(html_response.content).hexdigest() == first["sha256"]
    assert html_response.headers["x-report-sha256"] == first["sha256"]
    for evidence in (workspace["first"], workspace["second"]):
        assert evidence["evidence_reference"] in html and evidence["sha256"] in html
    assert workspace["event"]["source_record_ref"] in html
    assert "Automated candidate" in html and "Investigator hypothesis" in html
    assert "needs evidence" in html  # the R4 finding
    assert "does not determine guilt, intent or attribution" in html
    assert [r["version"] for r in api.get(f"/api/investigations/{case_id}/reports").json()] == [
        2,
        1,
    ]


def test_report_escapes_user_content_and_is_sandboxed(
    api: TestClient, workspace: dict[str, Any]
) -> None:
    report = api.post(f"/api/investigations/{workspace['case']['id']}/reports").json()

    response = api.get(f"/api/reports/{report['id']}/html")

    assert "<script" not in response.text
    assert "onerror=alert" not in response.text.replace("onerror=alert(1)&gt;", "")
    assert "&lt;script&gt;" in response.text
    csp = response.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "sandbox" in csp
    assert response.headers["content-disposition"].startswith("inline")


def test_report_download_is_audited(
    api: TestClient, workspace: dict[str, Any], db: Session
) -> None:
    report = api.post(f"/api/investigations/{workspace['case']['id']}/reports").json()

    response = api.get(f"/api/reports/{report['id']}/html", params={"download": True})

    assert response.headers["content-disposition"].startswith("attachment")
    assert db.scalars(select(AuditLog).where(AuditLog.action == "report.downloaded")).one()


def test_reports_not_generated_for_archived_cases(api: TestClient) -> None:
    case = create_investigation(api)
    archive(api, case["id"])
    assert (
        api.post(f"/api/investigations/{case['id']}/reports").json()["code"]
        == "investigation_archived"
    )


def test_case_summary_includes_casework(api: TestClient, workspace: dict[str, Any]) -> None:
    case_id = workspace["case"]["id"]
    api.post(
        f"/api/investigations/{case_id}/notes",
        json={"kind": "question", "body": "Who else had the laptop?"},
    )
    api.post(f"/api/investigations/{case_id}/reports")
    summary = api.get(f"/api/investigations/{case_id}/summary").json()
    assert (summary["hypothesis_count"], summary["note_count"], summary["report_count"]) == (
        1,
        1,
        1,
    )


# --- Access control ---------------------------------------------------------------------------


def test_other_investigators_cannot_reach_casework(
    api: TestClient, workspace: dict[str, Any], client_for: ClientFactory, other_investigator: User
) -> None:
    case_id = workspace["case"]["id"]
    h_id = workspace["hypothesis"]["id"]
    report = api.post(f"/api/investigations/{case_id}/reports").json()
    other = client_for(other_investigator)
    requests = [
        ("GET", f"/api/investigations/{case_id}/hypotheses", None),
        ("POST", f"/api/investigations/{case_id}/hypotheses", {"title": "Hijack"}),
        ("GET", f"/api/hypotheses/{h_id}", None),
        ("PATCH", f"/api/hypotheses/{h_id}", {"status": "investigator_supported"}),
        (
            "POST",
            f"/api/hypotheses/{h_id}/links",
            {
                "role": "supporting",
                "target_type": "evidence",
                "target_id": workspace["first"]["id"],
                "rationale": "xyz",
            },
        ),
        ("GET", f"/api/investigations/{case_id}/notes", None),
        ("POST", f"/api/investigations/{case_id}/notes", {"kind": "observation", "body": "x"}),
        ("GET", f"/api/investigations/{case_id}/reports", None),
        ("POST", f"/api/investigations/{case_id}/reports", None),
        ("GET", f"/api/reports/{report['id']}", None),
        ("GET", f"/api/reports/{report['id']}/html", None),
    ]
    for method, url, body in requests:
        assert other.request(method, url, json=body).status_code == 404, (method, url)
        assert client_for(None).request(method, url, json=body).status_code == 401, (method, url)


# --- Audit chain ------------------------------------------------------------------------------


def test_audit_chain_is_valid_and_detects_tampering(
    api: TestClient, workspace: dict[str, Any], db: Session
) -> None:
    assert verify_chain(db).valid

    entry = db.scalars(select(AuditLog).order_by(AuditLog.chain_index).offset(2).limit(1)).one()
    db.execute(update(AuditLog).where(AuditLog.id == entry.id).values(action="evidence.downloaded"))
    db.commit()

    result = verify_chain(db)
    assert not result.valid
    assert result.first_invalid_index == entry.chain_index
    assert result.problem == "content altered"


def test_audit_chain_detects_deleted_entries(
    api: TestClient, workspace: dict[str, Any], db: Session
) -> None:
    entry = db.scalars(select(AuditLog).order_by(AuditLog.chain_index).offset(1).limit(1)).one()
    db.delete(entry)
    db.commit()
    assert verify_chain(db).problem == "gap or reordering"


def test_audit_verify_endpoint_is_admin_only(
    client_for: ClientFactory, admin: User, investigator: User
) -> None:
    assert client_for(investigator).get("/api/audit/verify").status_code == 403
    response = client_for(admin).get("/api/audit/verify")
    assert response.status_code == 200
    assert response.json()["valid"] is True


# --- Rate limiting and headers ----------------------------------------------------------------


def test_failed_sign_ins_are_rate_limited(
    client_for: ClientFactory, make_user: UserFactory, settings: Any, db: Session
) -> None:
    user = make_user()
    client = client_for(None)
    for _ in range(settings.login_max_failures):
        assert (
            client.post(
                "/api/auth/login", json={"email": user.email, "password": "wrong-password"}
            ).status_code
            == 401
        )

    blocked = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})

    assert blocked.status_code == 429  # even the correct password is refused while blocked
    assert blocked.json()["code"] == "rate_limited"
    assert int(blocked.headers["retry-after"]) > 0
    assert db.scalars(select(AuditLog).where(AuditLog.action == "auth.login_rate_limited")).first()


def test_rate_limiter_window_expires() -> None:
    now = [0.0]
    limiter = FailureLimiter(2, 60, clock=lambda: now[0])
    limiter.record_failure("k")
    limiter.record_failure("k")
    assert limiter.retry_after("k") == pytest.approx(60)
    now[0] = 61
    assert limiter.retry_after("k") is None


def test_api_responses_carry_a_restrictive_csp(api: TestClient) -> None:
    csp = api.get("/api/investigations").headers["content-security-policy"]
    assert "default-src 'none'" in csp
    assert "content-security-policy" not in api.get("/api/docs").headers
