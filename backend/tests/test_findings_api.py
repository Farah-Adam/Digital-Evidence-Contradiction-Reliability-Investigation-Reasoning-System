"""Analysis runs, findings review, dependency links, reliability: API, persistence, access."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from tests.conftest import ClientFactory
from tests.evidence_helpers import upload
from tests.investigation_helpers import archive, create_investigation, set_status

CLOUD = (
    b'[{"timestamp": "2026-03-14T09:12:40Z", "event_type": "file_download",'
    b' "actor": "j.doe@example.test", "target": "Merger-Plan.pdf", "session_id": "S-1"},'
    b' {"timestamp": "2026-03-14T08:59:58Z", "event_type": "login_success",'
    b' "actor": "j.doe@example.test", "session_id": "S-1"},'
    b' {"timestamp": "2026-03-14T09:20:00Z", "event_type": "file_download",'
    b' "actor": "a.smith@example.test", "target": "Board.docx", "session_id": "S-1"}]'
)
ENDPOINT = b"2026-03-14 10:05:02 file_copy target=Merger-Plan.pdf device=LAPTOP-17\n"


@pytest.fixture
def analysed(api: TestClient) -> dict[str, Any]:
    case = create_investigation(api)
    cloud = upload(
        api,
        case["id"],
        CLOUD,
        filename="cloud.json",
        source_type="cloud_audit",
        clock_uncertainty_seconds=1,
    )
    endpoint = upload(
        api,
        case["id"],
        ENDPOINT,
        filename="endpoint.txt",
        source_type="endpoint_log",
        utc_offset="+01:00",
        clock_uncertainty_seconds=30,
    )
    run = api.post(f"/api/investigations/{case['id']}/analysis")
    assert run.status_code == 201, run.text
    findings = api.get(f"/api/investigations/{case['id']}/findings").json()["items"]
    return {
        "case": case,
        "cloud": cloud,
        "endpoint": endpoint,
        "run": run.json(),
        "findings": findings,
    }


def _by_type(findings: list[dict[str, Any]], finding_type: str) -> dict[str, Any]:
    return next(f for f in findings if f["finding_type"] == finding_type)


def test_analysis_detects_temporal_and_attribute_conflicts(analysed: dict[str, Any]) -> None:
    types = sorted(f["finding_type"] for f in analysed["findings"])
    assert types == ["attribute_conflict", "temporal_ordering_conflict"]
    run = analysed["run"]
    assert run["rule_versions"] == {"R1": "1.1.0", "R2": "1.1.0", "R3": "1.0.0", "R4": "1.0.0"}
    assert run["event_count"] == 4
    assert run["summary"]["new_findings"] == 2
    assert run["summary"]["r1_pair_classification"]["R1.download-precedes-local-copy"] == {
        "conflict": 1
    }
    reference = analysed["findings"][0]["finding_reference"]
    assert reference == f"{analysed['case']['case_reference']}-F001"


def test_finding_detail_is_traceable_to_source_records(
    api: TestClient, analysed: dict[str, Any]
) -> None:
    conflict = _by_type(analysed["findings"], "temporal_ordering_conflict")

    detail = api.get(f"/api/findings/{conflict['id']}").json()

    assert detail["status"] == "unresolved"
    assert "requires investigator review" in detail["automated_notice"]
    assert len(detail["events"]) == 2 and detail["missing_event_ids"] == []
    raws = {e["evidence_reference"]: e["raw_record"] for e in detail["events"]}
    assert raws[analysed["endpoint"]["evidence_reference"]] == ENDPOINT.decode().strip()
    assert {e["evidence_reference"] for e in detail["evidence"]} == {
        analysed["cloud"]["evidence_reference"],
        analysed["endpoint"]["evidence_reference"],
    }
    assert all(len(e["sha256"]) == 64 for e in detail["evidence"])
    assert any("investigator-declared offset" in note for note in detail["limitations"])
    assert detail["observed"]["classification"] == "conflict"


def test_rerun_keeps_identity_and_review(api: TestClient, analysed: dict[str, Any]) -> None:
    case_id = analysed["case"]["id"]
    finding = _by_type(analysed["findings"], "attribute_conflict")
    api.post(f"/api/findings/{finding['id']}/reviews", json={"status": "under_investigation"})

    second = api.post(f"/api/investigations/{case_id}/analysis").json()

    assert second["sequence_number"] == 2
    assert second["summary"]["new_findings"] == 0
    assert second["summary"]["refreshed_findings"] == 2
    after = api.get(f"/api/findings/{finding['id']}").json()
    assert after["finding_reference"] == finding["finding_reference"]
    assert after["status"] == "under_investigation"
    assert len(api.get(f"/api/investigations/{case_id}/findings").json()["items"]) == 2


def test_finding_is_retired_not_deleted_when_no_longer_detected(
    api: TestClient, analysed: dict[str, Any]
) -> None:
    case_id = analysed["case"]["id"]
    conflict = _by_type(analysed["findings"], "temporal_ordering_conflict")
    # The investigator learns the endpoint clock is unknown: the ordering is no longer decidable.
    api.patch(
        f"/api/evidence/{analysed['endpoint']['id']}", json={"clock_uncertainty_seconds": None}
    )

    run = api.post(f"/api/investigations/{case_id}/analysis").json()

    assert run["summary"]["no_longer_detected"] == 1
    old = api.get(f"/api/findings/{conflict['id']}").json()
    assert old["still_detected"] is False
    current = api.get(
        f"/api/investigations/{case_id}/findings", params={"include_retired": False}
    ).json()
    assert {f["finding_type"] for f in current["items"]} == {
        "attribute_conflict",
        "temporal_ordering_indeterminate",
    }


@pytest.mark.parametrize(
    "status", ["explained", "confirmed_conflict", "dismissed", "insufficient_evidence"]
)
def test_closing_statuses_require_a_resolution_note(
    api: TestClient, analysed: dict[str, Any], status: str
) -> None:
    finding_id = analysed["findings"][0]["id"]

    missing = api.post(f"/api/findings/{finding_id}/reviews", json={"status": status, "note": "  "})
    ok = api.post(
        f"/api/findings/{finding_id}/reviews",
        json={"status": status, "note": "Checked the NTP logs."},
    )

    assert missing.status_code == 400
    assert missing.json()["code"] == "resolution_note_required"
    assert ok.status_code == 200
    assert ok.json()["status"] == status
    assert ok.json()["resolution_note"] == "Checked the NTP logs."


def test_review_history_is_kept(
    api: TestClient, analysed: dict[str, Any], db: Session, investigator: User
) -> None:
    finding_id = analysed["findings"][0]["id"]
    url = f"/api/findings/{finding_id}/reviews"
    api.post(url, json={"status": "under_investigation"})
    api.post(url, json={"note": "Requested proxy logs from IT."})
    api.post(url, json={"status": "explained", "note": "Endpoint clock was 8 minutes fast."})
    api.post(url, json={"status": "unresolved", "note": "Reopened: clock evidence disputed."})

    detail = api.get(f"/api/findings/{finding_id}").json()

    assert [(r["from_status"], r["to_status"]) for r in detail["reviews"]] == [
        ("unresolved", "under_investigation"),
        (None, None),
        ("under_investigation", "explained"),
        ("explained", "unresolved"),
    ]
    assert detail["reviews"][1]["note"] == "Requested proxy logs from IT."
    assert detail["reviewed_by"]["id"] == str(investigator.id)
    actions = db.scalars(select(AuditLog.action)).all()
    assert actions.count("finding.reviewed") == 3
    assert actions.count("finding.commented") == 1


def test_review_validation(api: TestClient, analysed: dict[str, Any]) -> None:
    url = f"/api/findings/{analysed['findings'][0]['id']}/reviews"
    assert api.post(url, json={"note": ""}).json()["code"] == "empty_comment"
    assert api.post(url, json={"status": "unresolved"}).json()["code"] == "status_unchanged"
    assert api.post(url, json={"status": "true"}).status_code == 422
    assert (
        api.post(url, json={"status": "dismissed", "note": "x", "reviewed_by_id": "1"}).status_code
        == 422
    )


def test_findings_filters(api: TestClient, analysed: dict[str, Any]) -> None:
    url = f"/api/investigations/{analysed['case']['id']}/findings"
    assert api.get(url, params={"finding_type": "attribute_conflict"}).json()["total"] == 1
    assert api.get(url, params={"priority": "low"}).json()["total"] == 0
    assert api.get(url, params={"rule_id": "R1"}).json()["total"] == 1
    assert api.get(url, params={"evidence_id": analysed["endpoint"]["id"]}).json()["total"] == 1
    assert api.get(url, params={"status": "dismissed"}).json()["total"] == 0
    assert api.get(url, params={"rule_id": "DROP"}).status_code == 422


def test_case_summary_counts_unresolved_findings(api: TestClient, analysed: dict[str, Any]) -> None:
    summary = api.get(f"/api/investigations/{analysed['case']['id']}/summary").json()
    assert summary["findings_unresolved"] == 2
    assert summary["findings_total"] == 2


def test_rule_catalog_documents_every_rule(api: TestClient) -> None:
    rules = api.get("/api/analysis/rules").json()

    assert [r["id"] for r in rules] == ["R1", "R2", "R3", "R4"]
    for rule in rules:
        for key in (
            "name",
            "version",
            "description",
            "required_input",
            "comparison_method",
            "conditions",
            "output",
            "limitations",
            "definitions",
        ):
            assert rule[key], (rule["id"], key)


def test_analysis_requires_an_active_case(api: TestClient) -> None:
    case = create_investigation(api)
    set_status(api, case["id"], "closed")
    assert (
        api.post(f"/api/investigations/{case['id']}/analysis").json()["code"]
        == "investigation_closed"
    )
    archive(api, case["id"])
    assert (
        api.post(f"/api/investigations/{case['id']}/analysis").json()["code"]
        == "investigation_archived"
    )


# --- Dependency links --------------------------------------------------------------------


def test_dependency_link_creates_warning_and_limitations(
    api: TestClient, analysed: dict[str, Any]
) -> None:
    case_id = analysed["case"]["id"]
    copy = upload(
        api,
        case_id,
        CLOUD,
        filename="cloud-copy.json",
        source_type="cloud_audit",
        clock_uncertainty_seconds=1,
    )
    response = api.post(
        f"/api/investigations/{case_id}/evidence-relationships",
        json={
            "source_evidence_id": copy["id"],
            "related_evidence_id": analysed["cloud"]["id"],
            "relationship_type": "duplicate_of",
            "rationale": "Second export of the same audit log",
        },
    )
    assert response.status_code == 201
    assert response.json()["source_reference"] == copy["evidence_reference"]

    api.post(f"/api/investigations/{case_id}/analysis")
    findings = api.get(f"/api/investigations/{case_id}/findings").json()["items"]

    warning = _by_type(findings, "evidence_dependency")
    assert warning["priority"] == "low"
    detail = api.get(f"/api/findings/{warning['id']}").json()
    assert detail["observed"]["apparently_repeated_records"] == 3
    attribute = api.get(f"/api/findings/{_by_type(findings, 'attribute_conflict')['id']}").json()
    assert any("linked as dependent" in note for note in attribute["limitations"])


def test_dependency_link_validation(
    api: TestClient, analysed: dict[str, Any], client_for: ClientFactory, other_investigator: User
) -> None:
    case_id = analysed["case"]["id"]
    url = f"/api/investigations/{case_id}/evidence-relationships"
    body = {
        "source_evidence_id": analysed["cloud"]["id"],
        "related_evidence_id": analysed["endpoint"]["id"],
        "relationship_type": "shared_source",
        "rationale": "Both collected by the same EDR agent",
    }
    assert api.post(url, json=body).status_code == 201
    assert api.post(url, json=body).json()["code"] == "duplicate_link"
    assert (
        api.post(url, json={**body, "related_evidence_id": body["source_evidence_id"]}).json()[
            "code"
        ]
        == "self_link"
    )
    assert api.post(url, json={**body, "rationale": ""}).status_code == 422

    other = client_for(other_investigator)
    other_case = create_investigation(other)
    foreign = upload(other, other_case["id"])
    response = api.post(
        url,
        json={**body, "related_evidence_id": foreign["id"], "relationship_type": "derived_from"},
    )
    assert response.status_code == 404  # never link across cases


def test_dependency_link_removal_is_audited(
    api: TestClient, analysed: dict[str, Any], db: Session
) -> None:
    case_id = analysed["case"]["id"]
    link = api.post(
        f"/api/investigations/{case_id}/evidence-relationships",
        json={
            "source_evidence_id": analysed["cloud"]["id"],
            "related_evidence_id": analysed["endpoint"]["id"],
            "relationship_type": "dependent_on",
            "rationale": "Endpoint agent forwards to the cloud log",
        },
    ).json()

    assert api.delete(f"/api/evidence-relationships/{link['id']}").status_code == 204
    assert api.get(f"/api/investigations/{case_id}/evidence-relationships").json() == []
    removed = db.scalars(
        select(AuditLog).where(AuditLog.action == "evidence_relationship.removed")
    ).one()
    assert removed.details["rationale"] == "Endpoint agent forwards to the cloud log"


# --- Reliability ----------------------------------------------------------------------------

ASSESSMENT = {
    "provenance": "partial",
    "integrity": "verified",
    "completeness": "unknown",
    "timestamp_quality": "uncertain",
    "context": "limited",
    "corroboration": "possibly_dependent",
    "reasons": {
        "provenance": "Exported by IT; no custody form.",
        "integrity": "SHA-256 matches intake.",
        "completeness": "Export scope not documented.",
        "timestamp_quality": "Endpoint offset declared, not recorded.",
        "context": "Only one day of logs.",
        "corroboration": "Duplicated by a second export.",
    },
    "limitations": "Assessment made before the IT interview.",
}


def test_reliability_assessment_history(
    api: TestClient, analysed: dict[str, Any], investigator: User
) -> None:
    url = f"/api/evidence/{analysed['endpoint']['id']}/reliability"
    assert api.get(url).json() == {
        "evidence_id": analysed["endpoint"]["id"],
        "current": None,
        "history": [],
    }

    first = api.post(url, json=ASSESSMENT)
    second = api.post(
        url,
        json={
            **ASSESSMENT,
            "provenance": "documented",
            "reasons": {**ASSESSMENT["reasons"], "provenance": "Custody form received."},
        },
    )

    assert first.status_code == second.status_code == 201
    overview = api.get(url).json()
    assert overview["current"]["provenance"] == "documented"
    assert [h["provenance"] for h in overview["history"]] == ["documented", "partial"]
    assert overview["current"]["assessed_by"]["id"] == str(investigator.id)


@pytest.mark.parametrize(
    "change",
    [
        {"reasons": {**ASSESSMENT["reasons"], "context": ""}},
        {"reasons": {k: v for k, v in ASSESSMENT["reasons"].items() if k != "integrity"}},
        {"integrity": "93%"},
        {"corroboration": "strong"},
        {"score": 0.93},
    ],
)
def test_reliability_requires_reasons_and_qualitative_values(
    api: TestClient, analysed: dict[str, Any], change: dict[str, Any]
) -> None:
    response = api.post(
        f"/api/evidence/{analysed['endpoint']['id']}/reliability", json={**ASSESSMENT, **change}
    )
    assert response.status_code == 422


def test_reliability_suggestion_is_conservative(api: TestClient, analysed: dict[str, Any]) -> None:
    suggestion = api.get(
        f"/api/evidence/{analysed['endpoint']['id']}/reliability/suggestion"
    ).json()
    dims = suggestion["dimensions"]

    assert dims["integrity"]["suggested"] == "verified"
    assert "not that it was accurate at the source" in dims["integrity"]["basis"]
    assert dims["provenance"]["suggested"] == "unknown"  # no notes recorded at intake
    assert dims["context"]["suggested"] == "unknown"
    assert dims["completeness"]["suggested"] == "unknown"
    assert dims["timestamp_quality"]["suggested"] == "uncertain"  # declared offset
    assert dims["corroboration"]["suggested"] == "unknown"
    assert "suggestions only" in suggestion["notice"]


# --- Access control --------------------------------------------------------------------------


def test_other_investigators_cannot_reach_findings_or_assessments(
    client_for: ClientFactory, other_investigator: User, analysed: dict[str, Any]
) -> None:
    other = client_for(other_investigator)
    case_id = analysed["case"]["id"]
    finding_id = analysed["findings"][0]["id"]
    evidence_id = analysed["cloud"]["id"]
    requests = [
        ("POST", f"/api/investigations/{case_id}/analysis", None),
        ("GET", f"/api/investigations/{case_id}/analysis/runs", None),
        ("GET", f"/api/investigations/{case_id}/findings", None),
        ("GET", f"/api/findings/{finding_id}", None),
        ("POST", f"/api/findings/{finding_id}/reviews", {"status": "dismissed", "note": "x"}),
        ("GET", f"/api/investigations/{case_id}/evidence-relationships", None),
        ("GET", f"/api/evidence/{evidence_id}/reliability", None),
        ("POST", f"/api/evidence/{evidence_id}/reliability", ASSESSMENT),
        ("GET", f"/api/evidence/{evidence_id}/reliability/suggestion", None),
    ]
    for method, url, body in requests:
        response = other.request(method, url, json=body)
        assert response.status_code == 404, (method, url, response.status_code)
        assert client_for(None).request(method, url, json=body).status_code == 401
