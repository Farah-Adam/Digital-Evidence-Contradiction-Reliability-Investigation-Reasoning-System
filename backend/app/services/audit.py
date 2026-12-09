"""Audit trail. Entries are added in the same transaction as the action they describe, so an
action is never committed without its audit record (and vice versa)."""

import enum
import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import AuditLog, User


class AuditAction(enum.StrEnum):
    LOGIN_SUCCEEDED = "auth.login_succeeded"
    LOGIN_FAILED = "auth.login_failed"
    LOGOUT = "auth.logout"
    INVESTIGATION_CREATED = "investigation.created"
    INVESTIGATION_UPDATED = "investigation.updated"
    INVESTIGATION_STATUS_CHANGED = "investigation.status_changed"
    INVESTIGATION_ARCHIVED = "investigation.archived"
    INVESTIGATION_RESTORED = "investigation.restored"
    INVESTIGATION_DELETED = "investigation.deleted"
    EVIDENCE_UPLOADED = "evidence.uploaded"
    EVIDENCE_PROCESSED = "evidence.processed"
    EVIDENCE_INTEGRITY_VERIFIED = "evidence.integrity_verified"
    EVIDENCE_DOWNLOADED = "evidence.downloaded"
    EVIDENCE_METADATA_UPDATED = "evidence.metadata_updated"
    ANALYSIS_RUN = "analysis.run"
    FINDING_REVIEWED = "finding.reviewed"
    FINDING_COMMENTED = "finding.commented"
    RELATIONSHIP_CREATED = "evidence_relationship.created"
    RELATIONSHIP_REMOVED = "evidence_relationship.removed"
    RELIABILITY_ASSESSED = "reliability.assessed"
    HYPOTHESIS_CREATED = "hypothesis.created"
    HYPOTHESIS_UPDATED = "hypothesis.updated"
    HYPOTHESIS_LINK_ADDED = "hypothesis.link_added"
    HYPOTHESIS_LINK_REMOVED = "hypothesis.link_removed"
    NOTE_ADDED = "note.added"
    REPORT_GENERATED = "report.generated"
    REPORT_DOWNLOADED = "report.downloaded"
    LOGIN_RATE_LIMITED = "auth.login_rate_limited"


def _json_safe(value: Any) -> Any:
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_json_safe(v) for v in value]
    return value


# Arbitrary constant key for the PostgreSQL advisory lock that serialises chain appends.
AUDIT_CHAIN_LOCK_KEY = 7_311_947_204


def entry_digest(
    *,
    chain_index: int,
    prev_hash: str | None,
    occurred_at: datetime,
    actor_id: uuid.UUID | None,
    action: str,
    investigation_id: uuid.UUID | None,
    details: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "chain_index": chain_index,
            "prev_hash": prev_hash,
            "occurred_at": occurred_at.astimezone(UTC).isoformat(),
            "actor_id": str(actor_id) if actor_id else None,
            "action": action,
            "investigation_id": str(investigation_id) if investigation_id else None,
            "details": details,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record(
    db: Session,
    action: AuditAction,
    *,
    actor: User | None,
    investigation_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an entry to the chain, in the caller's transaction."""
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        # Held until the transaction ends: appends are serialised, so the chain is linear.
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": AUDIT_CHAIN_LOCK_KEY})
    db.flush()  # make earlier entries of this transaction visible to the tail query
    tail = db.execute(
        select(AuditLog.chain_index, AuditLog.entry_hash)
        .order_by(AuditLog.chain_index.desc())
        .limit(1)
    ).first()
    chain_index = (tail[0] + 1) if tail else 1
    prev_hash = tail[1] if tail else None
    payload = _json_safe(details or {})
    occurred_at = datetime.now(UTC)
    actor_id = actor.id if actor else None
    entry = AuditLog(
        occurred_at=occurred_at,
        action=action.value,
        actor_id=actor_id,
        investigation_id=investigation_id,
        details=payload,
        chain_index=chain_index,
        prev_hash=prev_hash,
        entry_hash=entry_digest(
            chain_index=chain_index,
            prev_hash=prev_hash,
            occurred_at=occurred_at,
            actor_id=actor_id,
            action=action.value,
            investigation_id=investigation_id,
            details=payload,
        ),
    )
    db.add(entry)
    db.flush()
    return entry


@dataclass
class ChainVerification:
    entries: int
    valid: bool
    first_invalid_index: int | None = None
    problem: str | None = None


def verify_chain(db: Session, *, batch: int = 1000) -> ChainVerification:
    """Recompute every entry's hash and check each links to its predecessor."""
    expected_prev: str | None = None
    expected_index = 1
    count = 0
    offset = 0
    while True:
        rows = db.scalars(
            select(AuditLog).order_by(AuditLog.chain_index).offset(offset).limit(batch)
        ).all()
        if not rows:
            break
        for entry in rows:
            count += 1
            if entry.chain_index != expected_index:
                return ChainVerification(count, False, entry.chain_index, "gap or reordering")
            if entry.prev_hash != expected_prev:
                return ChainVerification(count, False, entry.chain_index, "broken link")
            digest = entry_digest(
                chain_index=entry.chain_index,
                prev_hash=entry.prev_hash,
                occurred_at=entry.occurred_at,
                actor_id=entry.actor_id,
                action=entry.action,
                investigation_id=entry.investigation_id,
                details=entry.details,
            )
            if digest != entry.entry_hash:
                return ChainVerification(count, False, entry.chain_index, "content altered")
            expected_prev = entry.entry_hash
            expected_index += 1
        offset += batch
    return ChainVerification(count, True)


def list_for_investigation(
    db: Session, investigation_id: uuid.UUID, *, limit: int = 200
) -> Sequence[AuditLog]:
    statement = (
        select(AuditLog)
        .where(AuditLog.investigation_id == investigation_id)
        .order_by(AuditLog.occurred_at.desc(), AuditLog.id)
        .limit(limit)
    )
    return db.scalars(statement).all()
