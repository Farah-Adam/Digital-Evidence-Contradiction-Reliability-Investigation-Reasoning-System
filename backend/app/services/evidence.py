"""Evidence intake, integrity verification, processing, and access.

Forensic rules enforced here:
- The original bytes are hashed (SHA-256) while streaming in, stored read-only under a
  UUID-derived path, and re-hashed from disk before the record is committed.
- Nothing in the application ever rewrites or deletes an original.
- Parsing reads the stored original and re-verifies its hash first; a mismatch stops
  processing. Normalized events are derived data and can be regenerated.
- Event IDs are deterministic (evidence ID + record index), so re-processing keeps the
  identity of events that findings and hypotheses refer to.
"""

import hashlib
import logging
import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.models import (
    Evidence,
    EvidenceEvent,
    IntegrityStatus,
    Investigation,
    ProcessingStatus,
    User,
)
from app.models.types import utc_now
from app.normalization import TimeContext, normalize_record
from app.parsers import ParseError, get_parser
from app.parsers.base import decode_text
from app.parsers.registry import SUPPORTED_EXTENSIONS
from app.schemas.evidence import EvidenceIntakeMetadata, EvidenceMetadataUpdate
from app.services import audit
from app.services import investigations as investigation_service
from app.services.audit import AuditAction
from app.storage import EvidenceStorage, StorageError

logger = logging.getLogger(__name__)

EVENT_NAMESPACE = uuid.UUID("6f1c2a4e-8b0d-4c39-9a51-7d2e3f4b5c6d")
_NOT_FOUND = "Evidence not found."
_UNSAFE_FILENAME_CHARS = re.compile(r"[\x00-\x1f\x7f<>:\"|?*]")
PREVIEW_CHARS = 20_000


class UnsupportedFormatError(DomainError):
    status_code = 415
    default_code = "unsupported_format"


def event_id_for(evidence_id: uuid.UUID, record_index: int) -> uuid.UUID:
    return uuid.uuid5(EVENT_NAMESPACE, f"{evidence_id}:{record_index}")


# --- Filename handling ---------------------------------------------------------------------


def sanitize_filename(name: str) -> str:
    """Display-only filename: path components, control and reserved characters removed.
    The result is never used to build a filesystem path."""
    base = unicodedata.normalize("NFC", name).replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", base).strip().strip(".")
    if not cleaned:
        raise DomainError("A file name is required.", code="invalid_filename")
    if len(cleaned) > 255:
        stem, dot, ext = cleaned.rpartition(".")
        cleaned = (stem[: 250 - len(ext)] + dot + ext) if dot else cleaned[:255]
    return cleaned


def supported_extension(filename: str) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedFormatError(
            f"Unsupported file type '{extension or '(none)'}'. Supported: {supported}."
        )
    return extension


# --- Access --------------------------------------------------------------------------------


def get_for_user(db: Session, user: User, evidence_id: uuid.UUID) -> Evidence:
    evidence = db.scalar(
        select(Evidence).where(
            Evidence.id == evidence_id,
            Evidence.investigation_id.in_(investigation_service.accessible_ids(user)),
        )
    )
    if evidence is None:
        raise NotFoundError(_NOT_FOUND)
    return evidence


def list_for_investigation(
    db: Session, user: User, investigation_id: uuid.UUID
) -> Sequence[Evidence]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    return db.scalars(
        select(Evidence)
        .where(Evidence.investigation_id == investigation.id)
        .order_by(Evidence.sequence_number)
    ).all()


# --- Intake --------------------------------------------------------------------------------


@dataclass
class StagedUpload:
    """An upload streamed to a private temp file, with its hash computed on the way in."""

    temp_path: Path
    size_bytes: int
    sha256: str
    declared_media_type: str | None


def check_can_upload(db: Session, user: User, investigation_id: uuid.UUID) -> None:
    """Called before the request body is read, so unauthorized uploads cost nothing."""
    investigation_service.get_writable_for_user(db, user, investigation_id)


def intake(
    db: Session,
    storage: EvidenceStorage,
    user: User,
    investigation_id: uuid.UUID,
    filename: str,
    metadata: EvidenceIntakeMetadata,
    staged: StagedUpload,
) -> Evidence:
    display_name = sanitize_filename(filename)
    extension = supported_extension(display_name)
    if staged.size_bytes == 0:
        raise DomainError("The uploaded file is empty.", code="empty_file")

    # Lock the case row so concurrent uploads get distinct sequence numbers.
    investigation = investigation_service.get_writable_for_user(
        db, user, investigation_id, for_update=True
    )
    sequence = (
        db.scalar(
            select(func.max(Evidence.sequence_number)).where(
                Evidence.investigation_id == investigation.id
            )
        )
        or 0
    ) + 1
    evidence_id = uuid.uuid4()
    key = storage.original_key(investigation.id, evidence_id)

    storage.promote_original(staged.temp_path, key)
    try:
        stored_hash = storage.sha256_of(key)
        if stored_hash != staged.sha256:
            raise StorageError("Stored file does not match the hash computed during upload.")
        now = utc_now()
        evidence = Evidence(
            id=evidence_id,
            investigation_id=investigation.id,
            sequence_number=sequence,
            evidence_reference=f"{investigation.case_reference}-E{sequence:03d}",
            original_filename=display_name,
            file_extension=extension,
            declared_media_type=(staged.declared_media_type or None),
            size_bytes=staged.size_bytes,
            sha256=staged.sha256,
            storage_key=key,
            source_type=metadata.source_type,
            description=metadata.description,
            provenance_notes=metadata.provenance_notes,
            declared_utc_offset_minutes=metadata.utc_offset_minutes,
            clock_uncertainty_seconds=metadata.clock_uncertainty_seconds,
            uploaded_by_id=user.id,
            uploaded_at=now,
            integrity_status=IntegrityStatus.VERIFIED,
            last_verified_at=now,
            processing_status=ProcessingStatus.STORED,
        )
        db.add(evidence)
        audit.record(
            db,
            AuditAction.EVIDENCE_UPLOADED,
            actor=user,
            investigation_id=investigation.id,
            details={
                "evidence_id": evidence_id,
                "evidence_reference": evidence.evidence_reference,
                "original_filename": display_name,
                "size_bytes": staged.size_bytes,
                "sha256": staged.sha256,
                "source_type": metadata.source_type,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        _discard_original(storage, key)
        raise

    process(db, storage, user, evidence)
    return evidence


def _discard_original(storage: EvidenceStorage, key: str) -> None:
    """Only used when intake fails before the evidence record exists."""
    try:
        path = storage.original_path(key)
        path.chmod(0o600)
        path.unlink(missing_ok=True)
    except (OSError, StorageError, ValueError):
        logger.exception("Could not remove uncommitted original %s", key)


# --- Integrity -----------------------------------------------------------------------------


def _check_integrity(
    storage: EvidenceStorage, evidence: Evidence
) -> tuple[IntegrityStatus, str | None]:
    try:
        computed = storage.sha256_of(evidence.storage_key)
    except (OSError, StorageError, ValueError):
        logger.exception("Original unavailable for evidence %s", evidence.id)
        return IntegrityStatus.UNAVAILABLE, None
    status = IntegrityStatus.VERIFIED if computed == evidence.sha256 else IntegrityStatus.MISMATCH
    return status, computed


def verify_integrity(
    db: Session, storage: EvidenceStorage, user: User, evidence_id: uuid.UUID
) -> tuple[Evidence, str | None]:
    evidence = get_for_user(db, user, evidence_id)
    status, computed = _check_integrity(storage, evidence)
    evidence.integrity_status = status
    evidence.last_verified_at = utc_now()
    audit.record(
        db,
        AuditAction.EVIDENCE_INTEGRITY_VERIFIED,
        actor=user,
        investigation_id=evidence.investigation_id,
        details={
            "evidence_id": evidence.id,
            "evidence_reference": evidence.evidence_reference,
            "result": status,
            "expected_sha256": evidence.sha256,
            "computed_sha256": computed,
        },
    )
    db.commit()
    return evidence, computed


# --- Processing ----------------------------------------------------------------------------


def process(db: Session, storage: EvidenceStorage, user: User, evidence: Evidence) -> Evidence:
    """Parse and normalize the stored original. Replaces previously derived events."""
    status, computed = _check_integrity(storage, evidence)
    evidence.integrity_status = status
    evidence.last_verified_at = utc_now()
    parser = get_parser(evidence.file_extension)

    error: str | None = None
    warnings: list[str] = []
    rows: list[dict[str, Any]] = []
    rejected = 0
    if status != IntegrityStatus.VERIFIED:
        error = (
            "Integrity check failed before processing "
            f"({status.value}); the original was not parsed."
        )
    elif parser is None:  # cannot happen for accepted uploads; kept as a safeguard
        error = f"No parser for '{evidence.file_extension}' files."
    else:
        try:
            output = parser.parse(decode_text(storage.read_original(evidence.storage_key)))
        except ParseError as exc:
            error = str(exc)
        else:
            warnings = output.warnings
            rejected = output.rejected
            context = TimeContext(
                declared_offset_minutes=evidence.declared_utc_offset_minutes,
                clock_uncertainty_seconds=evidence.clock_uncertainty_seconds,
            )
            now = utc_now()
            for record in output.records:
                event = normalize_record(record, context)
                rows.append(
                    {
                        "id": event_id_for(evidence.id, event.record_index),
                        "investigation_id": evidence.investigation_id,
                        "evidence_id": evidence.id,
                        "record_index": event.record_index,
                        "source_record_ref": event.source_record_ref,
                        "raw_record": event.raw_record,
                        "event_type": event.event_type,
                        "timestamp_original": (event.timestamp_original or None)
                        and event.timestamp_original[:128],
                        "timestamp_utc": event.timestamp_utc,
                        "ts_earliest": event.ts_earliest,
                        "ts_latest": event.ts_latest,
                        "timezone_basis": event.timezone_basis.value,
                        "timezone_assumption": event.timezone_assumption,
                        "precision_seconds": event.precision_seconds,
                        "clock_uncertainty_seconds": event.clock_uncertainty_seconds,
                        "actor": event.actor and event.actor[:255],
                        "device": event.device and event.device[:255],
                        "source_ip": event.source_ip,
                        "target": event.target,
                        "session_id": event.session_id and event.session_id[:255],
                        "correlation_id": event.correlation_id and event.correlation_id[:255],
                        "attributes": event.attributes,
                        "warnings": event.warnings,
                        "parser_version": f"{output.parser}/{output.version}",
                        "created_at": now,
                    }
                )

    db.execute(delete(EvidenceEvent).where(EvidenceEvent.evidence_id == evidence.id))
    if rows:
        db.execute(insert(EvidenceEvent), rows)

    record_warning_count = sum(len(row["warnings"]) for row in rows)
    evidence.parser_name = parser.name if parser else None
    evidence.parser_version = parser.version if parser else None
    evidence.processed_at = utc_now()
    evidence.event_count = len(rows)
    evidence.rejected_record_count = rejected
    evidence.parse_warnings = warnings
    evidence.warning_count = len(warnings) + record_warning_count
    evidence.parse_error = error
    if error is not None:
        evidence.processing_status = ProcessingStatus.FAILED
    elif warnings or rejected or record_warning_count:
        evidence.processing_status = ProcessingStatus.PROCESSED_WITH_WARNINGS
    else:
        evidence.processing_status = ProcessingStatus.PROCESSED

    report = {
        "evidence_id": str(evidence.id),
        "evidence_reference": evidence.evidence_reference,
        "original_sha256": evidence.sha256,
        "sha256_at_processing": computed,
        "parser": evidence.parser_name,
        "parser_version": evidence.parser_version,
        "processed_at": evidence.processed_at.isoformat(),
        "status": evidence.processing_status.value,
        "error": error,
        "event_count": len(rows),
        "rejected_records": rejected,
        "file_warnings": warnings,
        "record_warnings": {
            row["source_record_ref"]: row["warnings"] for row in rows if row["warnings"]
        },
    }
    try:
        storage.write_derived_json(
            evidence.investigation_id, evidence.id, "parse-report.json", report
        )
    except (OSError, StorageError):
        logger.exception("Could not write derived parse report for %s", evidence.id)

    audit.record(
        db,
        AuditAction.EVIDENCE_PROCESSED,
        actor=user,
        investigation_id=evidence.investigation_id,
        details={
            "evidence_id": evidence.id,
            "evidence_reference": evidence.evidence_reference,
            "status": evidence.processing_status,
            "parser": f"{evidence.parser_name}/{evidence.parser_version}",
            "event_count": len(rows),
            "rejected_records": rejected,
            "error": error,
        },
    )
    db.commit()
    db.refresh(evidence)
    return evidence


def reprocess(
    db: Session, storage: EvidenceStorage, user: User, evidence_id: uuid.UUID
) -> Evidence:
    evidence = get_for_user(db, user, evidence_id)
    investigation_service.get_writable_for_user(db, user, evidence.investigation_id)
    return process(db, storage, user, evidence)


def update_metadata(
    db: Session,
    storage: EvidenceStorage,
    user: User,
    evidence_id: uuid.UUID,
    data: EvidenceMetadataUpdate,
) -> Evidence:
    """Correct intake metadata. Changing timing metadata re-normalizes the events."""
    evidence = get_for_user(db, user, evidence_id)
    investigation_service.get_writable_for_user(db, user, evidence.investigation_id)

    requested: dict[str, Any] = {}
    for name in data.model_fields_set:
        value = getattr(data, name)
        if name == "utc_offset":
            requested["declared_utc_offset_minutes"] = EvidenceIntakeMetadata(
                source_type=evidence.source_type, utc_offset=value
            ).utc_offset_minutes
        elif name in ("description", "provenance_notes"):
            if value is None:
                raise DomainError(f"{name} cannot be null.", code="validation_error")
            requested[name] = value
        else:
            requested[name] = value

    changes = {
        name: {"from": getattr(evidence, name), "to": value}
        for name, value in requested.items()
        if getattr(evidence, name) != value
    }
    if not changes:
        return evidence
    for name, change in changes.items():
        setattr(evidence, name, change["to"])
    audit.record(
        db,
        AuditAction.EVIDENCE_METADATA_UPDATED,
        actor=user,
        investigation_id=evidence.investigation_id,
        details={
            "evidence_id": evidence.id,
            "evidence_reference": evidence.evidence_reference,
            "changes": changes,
        },
    )
    db.commit()
    if {"declared_utc_offset_minutes", "clock_uncertainty_seconds"} & changes.keys():
        return process(db, storage, user, evidence)
    db.refresh(evidence)
    return evidence


# --- Reading originals -----------------------------------------------------------------


def download(
    db: Session, storage: EvidenceStorage, user: User, evidence_id: uuid.UUID
) -> tuple[Evidence, bytes]:
    evidence = get_for_user(db, user, evidence_id)
    try:
        data = storage.read_original(evidence.storage_key)
    except (OSError, StorageError, ValueError) as exc:
        raise ConflictError(
            "The stored original is unavailable.", code="original_unavailable"
        ) from exc
    matches = hashlib.sha256(data).hexdigest() == evidence.sha256
    audit.record(
        db,
        AuditAction.EVIDENCE_DOWNLOADED,
        actor=user,
        investigation_id=evidence.investigation_id,
        details={
            "evidence_id": evidence.id,
            "evidence_reference": evidence.evidence_reference,
            "hash_matched": matches,
        },
    )
    db.commit()
    if not matches:
        raise ConflictError(
            "The stored original no longer matches its intake SHA-256; download refused.",
            code="integrity_mismatch",
        )
    return evidence, data


def preview(
    db: Session, storage: EvidenceStorage, user: User, evidence_id: uuid.UUID
) -> tuple[str, bool, int]:
    evidence = get_for_user(db, user, evidence_id)
    try:
        data = storage.read_original(evidence.storage_key)
    except (OSError, StorageError, ValueError) as exc:
        raise ConflictError(
            "The stored original is unavailable.", code="original_unavailable"
        ) from exc
    try:
        text = decode_text(data)
    except ParseError as exc:
        raise ConflictError(str(exc), code="not_text") from exc
    return text[:PREVIEW_CHARS], len(text) > PREVIEW_CHARS, len(data)


# --- Events --------------------------------------------------------------------------------


@dataclass
class EventFilters:
    evidence_id: uuid.UUID | None = None
    event_type: str | None = None
    actor: str | None = None
    device: str | None = None
    session_id: str | None = None
    timezone_basis: str | None = None
    q: str | None = None
    time_from: Any = None
    time_to: Any = None
    limit: int = 100
    offset: int = 0


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_events(
    db: Session, user: User, investigation_id: uuid.UUID, filters: EventFilters
) -> tuple[Sequence[EvidenceEvent], int]:
    investigation: Investigation = investigation_service.get_for_user(db, user, investigation_id)
    statement = select(EvidenceEvent).where(EvidenceEvent.investigation_id == investigation.id)
    if filters.evidence_id:
        statement = statement.where(EvidenceEvent.evidence_id == filters.evidence_id)
    for column, value in (
        (EvidenceEvent.event_type, filters.event_type),
        (EvidenceEvent.timezone_basis, filters.timezone_basis),
    ):
        if value:
            statement = statement.where(column == value)
    for column, value in (
        (EvidenceEvent.actor, filters.actor),
        (EvidenceEvent.device, filters.device),
        (EvidenceEvent.session_id, filters.session_id),
    ):
        if value:
            statement = statement.where(column.ilike(_like(value), escape="\\"))
    if filters.q:
        pattern = _like(filters.q)
        statement = statement.where(
            or_(
                *(
                    column.ilike(pattern, escape="\\")
                    for column in (
                        EvidenceEvent.event_type,
                        EvidenceEvent.actor,
                        EvidenceEvent.device,
                        EvidenceEvent.target,
                        EvidenceEvent.source_ip,
                        EvidenceEvent.session_id,
                        EvidenceEvent.correlation_id,
                        EvidenceEvent.raw_record,
                    )
                )
            )
        )
    # Interval overlap: keep events whose possible time range touches the window.
    if filters.time_from is not None:
        statement = statement.where(EvidenceEvent.ts_latest >= filters.time_from)
    if filters.time_to is not None:
        statement = statement.where(EvidenceEvent.ts_earliest <= filters.time_to)

    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = db.scalars(
        statement.order_by(
            EvidenceEvent.timestamp_utc.is_(None),
            EvidenceEvent.timestamp_utc,
            EvidenceEvent.evidence_id,
            EvidenceEvent.record_index,
        )
        .limit(filters.limit)
        .offset(filters.offset)
    ).all()
    return items, total


def get_event_for_user(db: Session, user: User, event_id: uuid.UUID) -> EvidenceEvent:
    event = db.scalar(
        select(EvidenceEvent).where(
            EvidenceEvent.id == event_id,
            EvidenceEvent.investigation_id.in_(investigation_service.accessible_ids(user)),
        )
    )
    if event is None:
        raise NotFoundError("Event not found.")
    return event
