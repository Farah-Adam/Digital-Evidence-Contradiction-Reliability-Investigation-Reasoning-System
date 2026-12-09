"""Evidence intake, preservation, integrity, processing, access control and traceability."""

import stat
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AuditLog, Evidence, User
from tests.conftest import ClientFactory
from tests.evidence_helpers import AUTH_CSV, sha256, upload
from tests.investigation_helpers import archive, create_investigation, set_status


@pytest.fixture
def case(api: TestClient) -> dict[str, str]:
    return create_investigation(api)


def _original_path(settings: Settings, db: Session, evidence_id: str) -> Path:
    evidence = db.get_one(Evidence, uuid.UUID(evidence_id))
    return settings.storage_root.resolve() / "original" / evidence.storage_key


# --- Intake ----------------------------------------------------------------------------------


def test_upload_preserves_original_and_records_hash(
    api: TestClient, case: dict[str, str], settings: Settings, db: Session
) -> None:
    body = upload(
        api,
        case["id"],
        description="Okta export",
        provenance_notes="Exported by IT admin on 2026-03-15; transferred via encrypted USB.",
        clock_uncertainty_seconds=2,
    )

    assert body["evidence_reference"] == f"{case['case_reference']}-E001"
    assert body["sha256"] == sha256(AUTH_CSV)
    assert body["size_bytes"] == len(AUTH_CSV)
    assert body["integrity_status"] == "verified"
    assert body["processing_status"] == "processed"
    assert body["event_count"] == 2
    assert body["parser_name"] == "csv-records"
    assert body["parser_version"] == "1.0.0"
    assert body["clock_uncertainty_seconds"] == 2
    assert body["declared_media_type"] == "text/csv"

    path = _original_path(settings, db, body["id"])
    assert path.read_bytes() == AUTH_CSV  # byte-for-byte original
    assert not path.stat().st_mode & stat.S_IWUSR  # read-only on disk
    assert path.name == body["id"]  # on-disk name is the UUID, not the upload name
    assert (
        settings.storage_root / "derived" / case["id"] / body["id"] / "parse-report.json"
    ).exists()
    assert list((settings.storage_root / "tmp").iterdir()) == []


def test_evidence_references_are_sequential_per_case(api: TestClient, case: dict[str, str]) -> None:
    refs = [upload(api, case["id"])["evidence_reference"] for _ in range(2)]
    assert [r[-4:] for r in refs] == ["E001", "E002"]


@pytest.mark.parametrize(
    ("filename", "displayed"),
    [
        ("../../../etc/passwd.csv", "passwd.csv"),
        ("..\\..\\windows\\win.ini.csv", "win.ini.csv"),
        ("C:\\evil\\<script>.csv", "_script_.csv"),
        ("report\x00.csv", "report_.csv"),
    ],
)
def test_hostile_filenames_never_reach_the_filesystem(
    api: TestClient,
    case: dict[str, str],
    settings: Settings,
    db: Session,
    filename: str,
    displayed: str,
) -> None:
    body = upload(api, case["id"], filename=filename)

    assert body["original_filename"] == displayed
    path = _original_path(settings, db, body["id"])
    assert path.is_relative_to(settings.storage_root.resolve() / "original")
    assert not (settings.storage_root.parent / "etc").exists()


@pytest.mark.parametrize(
    "filename", ["malware.exe", "image.png", "archive.zip", "noextension", "log.csv.exe"]
)
def test_unsupported_types_are_rejected_before_storage(
    api: TestClient, case: dict[str, str], settings: Settings, filename: str
) -> None:
    response = api.post(
        f"/api/investigations/{case['id']}/evidence",
        params={"filename": filename, "source_type": "other"},
        content=b"MZ\x90\x00",
    )

    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_format"
    assert not (settings.storage_root / "original").exists() or not any(
        (settings.storage_root / "original").rglob("*")
    )


@pytest.mark.parametrize("chunked", [False, True])
def test_oversized_upload_is_rejected(
    api: TestClient, case: dict[str, str], settings: Settings, chunked: bool
) -> None:
    data = b"a" * (settings.max_upload_bytes + 1)
    # Chunked bodies carry no Content-Length, so the limit must be enforced while streaming.
    body = (data[i : i + 4096] for i in range(0, len(data), 4096)) if chunked else data

    response = api.post(
        f"/api/investigations/{case['id']}/evidence",
        params={"filename": "big.csv", "source_type": "other"},
        content=body,
    )

    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"
    tmp = settings.storage_root / "tmp"
    assert not tmp.exists() or list(tmp.iterdir()) == []
    original = settings.storage_root / "original"
    assert not original.exists() or not any(original.rglob("*"))


def test_empty_upload_is_rejected(api: TestClient, case: dict[str, str]) -> None:
    body = upload(api, case["id"], b"", expected=400)
    assert body["code"] == "empty_file"


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"source_type": "malware_sample"}, "source_type"),
        ({"utc_offset": "Europe/London"}, "utc_offset"),
        ({"clock_uncertainty_seconds": "-1"}, "clock_uncertainty_seconds"),
    ],
)
def test_invalid_intake_metadata_is_rejected(
    api: TestClient, case: dict[str, str], params: dict[str, str], field: str
) -> None:
    response = api.post(
        f"/api/investigations/{case['id']}/evidence",
        params={"filename": "a.csv", "source_type": "other", **params},
        content=AUTH_CSV,
    )
    assert response.status_code == 422
    assert field in response.text


def test_unparseable_file_is_preserved_but_marked_failed(
    api: TestClient, case: dict[str, str]
) -> None:
    data = b'{"events": [ {"broken": '
    body = upload(api, case["id"], data, filename="cloud.json", source_type="cloud_audit")

    assert body["processing_status"] == "failed"
    assert body["sha256"] == sha256(data)
    assert body["event_count"] == 0
    assert "Malformed JSON" in body["parse_error"]


def test_non_utf8_file_fails_safely(api: TestClient, case: dict[str, str]) -> None:
    body = upload(api, case["id"], "timestamp\ncafé\n".encode("latin-1"), filename="x.csv")
    assert body["processing_status"] == "failed"
    assert "UTF-8" in body["parse_error"]


def test_text_file_in_unsupported_shape_extracts_nothing(
    api: TestClient, case: dict[str, str]
) -> None:
    body = upload(
        api, case["id"], b"free text notes\nnot a log\n", filename="notes.txt", source_type="other"
    )

    assert body["processing_status"] == "processed_with_warnings"
    assert body["event_count"] == 0
    assert body["rejected_record_count"] == 2


def test_upload_requires_an_active_case(api: TestClient, case: dict[str, str]) -> None:
    set_status(api, case["id"], "closed")
    assert upload(api, case["id"], expected=409)["code"] == "investigation_closed"
    archive_case = create_investigation(api)
    archive(api, archive_case["id"])
    assert upload(api, archive_case["id"], expected=409)["code"] == "investigation_archived"


def test_intake_is_audited(
    api: TestClient, case: dict[str, str], db: Session, investigator: User
) -> None:
    body = upload(api, case["id"])

    actions = {e.action: e for e in db.scalars(select(AuditLog)).all()}
    assert actions["evidence.uploaded"].details["sha256"] == body["sha256"]
    assert actions["evidence.uploaded"].actor_id == investigator.id
    assert actions["evidence.processed"].details["event_count"] == 2


# --- Integrity -------------------------------------------------------------------------------


def test_verify_integrity_detects_tampering(
    api: TestClient, case: dict[str, str], settings: Settings, db: Session
) -> None:
    body = upload(api, case["id"])
    ok = api.post(f"/api/evidence/{body['id']}/verify").json()
    assert ok["status"] == "verified"
    assert ok["computed_sha256"] == ok["expected_sha256"]

    path = _original_path(settings, db, body["id"])  # simulate tampering outside the app
    path.chmod(0o600)
    path.write_bytes(AUTH_CSV + b"2026-03-14T11:00:00Z,login_success,mallory,S-9,192.0.2.1\n")

    bad = api.post(f"/api/evidence/{body['id']}/verify").json()
    assert bad["status"] == "mismatch"
    assert bad["computed_sha256"] != bad["expected_sha256"]
    assert api.get(f"/api/evidence/{body['id']}/download").status_code == 409
    reprocessed = api.post(f"/api/evidence/{body['id']}/process").json()
    assert reprocessed["processing_status"] == "failed"
    assert "Integrity check failed" in reprocessed["parse_error"]


def test_download_returns_exact_bytes_as_inert_attachment(
    api: TestClient, case: dict[str, str]
) -> None:
    body = upload(api, case["id"], filename="auth log.csv")

    response = api.get(f"/api/evidence/{body['id']}/download")

    assert response.status_code == 200
    assert response.content == AUTH_CSV
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-disposition"] == 'attachment; filename="auth log.csv"'
    assert response.headers["x-evidence-sha256"] == sha256(AUTH_CSV)
    assert response.headers["x-content-type-options"] == "nosniff"


def test_preview_returns_text(api: TestClient, case: dict[str, str]) -> None:
    body = upload(api, case["id"])
    preview = api.get(f"/api/evidence/{body['id']}/preview").json()
    assert preview["text"] == AUTH_CSV.decode()
    assert preview["truncated"] is False


# --- Events and traceability -----------------------------------------------------------------


def test_events_are_normalized_and_traceable(api: TestClient, case: dict[str, str]) -> None:
    body = upload(api, case["id"], clock_uncertainty_seconds=2)

    listing = api.get(f"/api/investigations/{case['id']}/events").json()
    assert listing["total"] == 2
    first = listing["items"][0]
    assert first["event_type"] == "login_success"
    assert first["timestamp_original"] == "2026-03-14T09:59:57+01:00"
    assert first["timestamp_utc"].startswith("2026-03-14T08:59:57")
    assert first["timezone_basis"] == "explicit_offset"

    detail = api.get(f"/api/events/{first['id']}").json()
    assert detail["evidence_id"] == body["id"]
    assert detail["evidence_reference"] == body["evidence_reference"]
    assert detail["source_record_ref"] == "row 2 (line 2)"
    assert detail["raw_record"] in AUTH_CSV.decode()
    assert detail["actor"] == "j.doe@example.test"
    assert detail["timestamp_quality"] == "known"
    assert detail["parser_version"] == "csv-records/1.0.0"


def test_event_filters(api: TestClient, case: dict[str, str]) -> None:
    upload(api, case["id"])
    url = f"/api/investigations/{case['id']}/events"

    assert api.get(url, params={"event_type": "logout"}).json()["total"] == 1
    assert api.get(url, params={"q": "198.51.100"}).json()["total"] == 2
    window = {"time_from": "2026-03-14T09:30:00Z", "time_to": "2026-03-14T10:00:00Z"}
    assert api.get(url, params=window).json()["total"] == 1
    assert api.get(url, params={"time_from": "2026-03-14T09:30:00"}).status_code == 400


def test_metadata_correction_renormalizes_with_stable_event_ids(
    api: TestClient, case: dict[str, str], db: Session
) -> None:
    data = b"2026-03-14 10:05:02 file_copy target=plan.pdf\n"
    body = upload(api, case["id"], data, filename="endpoint.txt", source_type="endpoint_log")
    url = f"/api/investigations/{case['id']}/events"
    before = api.get(url).json()["items"][0]
    assert before["timezone_basis"] == "unknown"
    assert before["timestamp_utc"] is None

    response = api.patch(
        f"/api/evidence/{body['id']}",
        json={"utc_offset": "+01:00", "clock_uncertainty_seconds": 30},
    )

    assert response.status_code == 200
    assert response.json()["declared_utc_offset"] == "UTC+01:00"
    after = api.get(url).json()["items"][0]
    assert after["id"] == before["id"]  # same event identity after re-processing
    assert after["timezone_basis"] == "declared_offset"
    assert after["timestamp_utc"].startswith("2026-03-14T09:05:02")
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "evidence.metadata_updated")).one()
    assert entry.details["changes"]["clock_uncertainty_seconds"] == {"from": None, "to": 30.0}


def test_metadata_update_cannot_touch_the_original(api: TestClient, case: dict[str, str]) -> None:
    body = upload(api, case["id"])
    for field in ("sha256", "original_filename", "size_bytes", "storage_key"):
        response = api.patch(f"/api/evidence/{body['id']}", json={field: "x"})
        assert response.status_code == 422


def test_case_with_evidence_cannot_be_deleted(client_for: ClientFactory, admin: User) -> None:
    lead = client_for(admin)
    case = create_investigation(lead)
    upload(lead, case["id"])
    archive(lead, case["id"])

    response = lead.delete(
        f"/api/investigations/{case['id']}", params={"confirm_reference": case["case_reference"]}
    )

    assert response.status_code == 409
    assert response.json()["code"] == "investigation_has_content"


# --- Access control (IDOR / BOLA) -----------------------------------------------------------


@pytest.fixture
def victim_evidence(client_for: ClientFactory, other_investigator: User) -> dict[str, str]:
    owner = client_for(other_investigator)
    case = create_investigation(owner, title="Ben's case")
    body = upload(owner, case["id"])
    event_id = owner.get(f"/api/investigations/{case['id']}/events").json()["items"][0]["id"]
    return {"case": case["id"], "evidence": body["id"], "event": event_id}


@pytest.mark.parametrize(
    ("method", "template"),
    [
        ("GET", "/api/investigations/{case}/evidence"),
        ("POST", "/api/investigations/{case}/evidence?filename=x.csv&source_type=other"),
        ("GET", "/api/investigations/{case}/events"),
        ("GET", "/api/evidence/{evidence}"),
        ("PATCH", "/api/evidence/{evidence}"),
        ("POST", "/api/evidence/{evidence}/verify"),
        ("POST", "/api/evidence/{evidence}/process"),
        ("GET", "/api/evidence/{evidence}/preview"),
        ("GET", "/api/evidence/{evidence}/download"),
        ("GET", "/api/events/{event}"),
    ],
)
def test_other_investigators_cannot_reach_evidence(
    api: TestClient,
    client_for: ClientFactory,
    victim_evidence: dict[str, str],
    method: str,
    template: str,
) -> None:
    url = template.format(**victim_evidence)
    kwargs: dict[str, object] = {"json": {"description": "x"}} if method == "PATCH" else {}
    if method == "POST" and "filename" in url:
        kwargs = {"content": AUTH_CSV}

    response = api.request(method, url, **kwargs)  # type: ignore[arg-type]

    assert response.status_code == 404
    assert "Ben" not in response.text
    assert client_for(None).request(method, url, **kwargs).status_code == 401  # type: ignore[arg-type]


def test_admin_can_access_any_evidence(
    client_for: ClientFactory, admin: User, victim_evidence: dict[str, str]
) -> None:
    lead = client_for(admin)
    assert lead.get(f"/api/evidence/{victim_evidence['evidence']}").status_code == 200
    assert lead.get(f"/api/events/{victim_evidence['event']}").status_code == 200
