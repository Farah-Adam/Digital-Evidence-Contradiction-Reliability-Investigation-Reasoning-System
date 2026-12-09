"""Investigation (case) management: access policy, lifecycle rules, and persistence.

Access policy (enforced here, in the queries themselves):
- an investigator can see and act on only the investigations they own;
- an admin (case supervisor) can see and act on all investigations;
- an investigation the user may not access is reported as *not found*, so its existence
  is not disclosed (prevents IDOR/BOLA enumeration).

Lifecycle rules:
- status transitions follow ``STATUS_TRANSITIONS``;
- a closed investigation is read-only except for being reopened;
- only a closed investigation can be archived; an archived one is fully read-only until
  restored;
- permanent deletion requires an admin, an archived investigation, and the case reference
  typed back as confirmation. The audit trail is kept after deletion.
"""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models import (
    STATUS_TRANSITIONS,
    CaseReferenceCounter,
    Investigation,
    InvestigationPriority,
    InvestigationStatus,
    User,
)
from app.models.types import utc_now
from app.schemas.investigation import (
    CaseSummary,
    InvestigationCreate,
    InvestigationFilters,
    InvestigationPermissions,
    InvestigationStats,
    InvestigationUpdate,
)
from app.services import audit
from app.services.audit import AuditAction

CASE_REFERENCE_PREFIX = "DF"
_NOT_FOUND = "Investigation not found."


# --- Access ------------------------------------------------------------------------------


def _accessible(user: User) -> Select[Investigation]:
    statement = select(Investigation)
    if not user.is_admin:
        statement = statement.where(Investigation.owner_id == user.id)
    return statement


def accessible_ids(user: User) -> Select[uuid.UUID]:
    """Subquery of investigation IDs the user may access. Child resources (evidence,
    events, findings, ...) are always filtered through this, so the same policy applies."""
    statement = select(Investigation.id)
    if not user.is_admin:
        statement = statement.where(Investigation.owner_id == user.id)
    return statement


def get_for_user(
    db: Session, user: User, investigation_id: uuid.UUID, *, for_update: bool = False
) -> Investigation:
    statement = _accessible(user).where(Investigation.id == investigation_id)
    if for_update:
        statement = statement.with_for_update(of=Investigation)
    investigation = db.scalar(statement)
    if investigation is None:
        raise NotFoundError(_NOT_FOUND)
    return investigation


def ensure_content_writable(investigation: Investigation) -> None:
    """Case content (evidence, analysis, hypotheses) may change only while the case is
    active: archived cases are read-only, closed cases must be reopened first."""
    if investigation.is_archived:
        raise ConflictError(
            "This investigation is archived and read-only. Restore it before making changes.",
            code="investigation_archived",
        )
    if investigation.status == InvestigationStatus.CLOSED:
        raise ConflictError(
            "This investigation is closed. Reopen it before changing its contents.",
            code="investigation_closed",
        )


def get_writable_for_user(
    db: Session, user: User, investigation_id: uuid.UUID, *, for_update: bool = False
) -> Investigation:
    investigation = get_for_user(db, user, investigation_id, for_update=for_update)
    ensure_content_writable(investigation)
    return investigation


def _case_content_count(db: Session, investigation_id: uuid.UUID) -> int:
    """Rows in any table holding case content. Deletion is refused while any exist, so
    preserved evidence can never be orphaned by deleting its case."""
    from app.models import CASE_CONTENT_MODELS

    return sum(
        db.scalar(
            select(func.count())
            .select_from(model)
            .where(model.investigation_id == investigation_id)
        )
        or 0
        for model in CASE_CONTENT_MODELS
    )


def permissions_for(user: User, investigation: Investigation) -> InvestigationPermissions:
    """Assumes the user already has access (see ``get_for_user``)."""
    archived = investigation.is_archived
    closed = investigation.status == InvestigationStatus.CLOSED
    return InvestigationPermissions(
        can_edit=not archived and not closed,
        can_change_status=not archived,
        can_archive=not archived and closed,
        can_restore=archived,
        can_delete=archived and user.is_admin,
    )


def allowed_transitions(investigation: Investigation) -> list[InvestigationStatus]:
    if investigation.is_archived:
        return []
    allowed = STATUS_TRANSITIONS[investigation.status]
    return [status for status in InvestigationStatus if status in allowed]


# --- Case references ---------------------------------------------------------------------


def _next_case_reference(db: Session, year: int) -> str:
    """Atomically take the next number for ``year``. The UPDATE locks the counter row, so
    concurrent creations are serialised and references are unique and never reused."""
    for _ in range(3):
        value = db.execute(
            update(CaseReferenceCounter)
            .where(CaseReferenceCounter.year == year)
            .values(last_value=CaseReferenceCounter.last_value + 1)
            .returning(CaseReferenceCounter.last_value)
        ).scalar_one_or_none()
        if value is not None:
            return f"{CASE_REFERENCE_PREFIX}-{year}-{value:04d}"
        try:
            with db.begin_nested():
                db.add(CaseReferenceCounter(year=year, last_value=0))
        except IntegrityError:
            pass  # Another request created this year's counter first; retry the UPDATE.
    raise RuntimeError("Could not allocate a case reference.")


# --- Queries -----------------------------------------------------------------------------


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_for_user(
    db: Session, user: User, filters: InvestigationFilters
) -> tuple[Sequence[Investigation], int]:
    statement = _accessible(user)

    if filters.archived == "exclude":
        statement = statement.where(Investigation.archived_at.is_(None))
    elif filters.archived == "only":
        statement = statement.where(Investigation.archived_at.is_not(None))
    if filters.status:
        statement = statement.where(Investigation.status.in_(filters.status))
    if filters.priority:
        statement = statement.where(Investigation.priority.in_(filters.priority))
    if filters.investigation_type:
        statement = statement.where(
            Investigation.investigation_type.in_(filters.investigation_type)
        )
    if filters.q:
        pattern = f"%{_escape_like(filters.q)}%"
        statement = statement.where(
            or_(
                Investigation.title.ilike(pattern, escape="\\"),
                Investigation.case_reference.ilike(pattern, escape="\\"),
                Investigation.description.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0

    order_by = {
        "updated_desc": (Investigation.updated_at.desc(), Investigation.id),
        "created_desc": (Investigation.created_at.desc(), Investigation.id),
        "reference_asc": (Investigation.case_reference.asc(),),
    }[filters.sort]
    items = db.scalars(
        statement.order_by(*order_by).limit(filters.limit).offset(filters.offset)
    ).all()
    return items, total


def stats_for_user(db: Session, user: User) -> InvestigationStats:
    base = _accessible(user).subquery()
    active = select(base).where(base.c.archived_at.is_(None)).subquery()

    by_status = dict.fromkeys(InvestigationStatus, 0)
    for status, count in db.execute(
        select(active.c.status, func.count()).group_by(active.c.status)
    ):
        by_status[InvestigationStatus(status)] = count

    by_priority = dict.fromkeys(InvestigationPriority, 0)
    for priority, count in db.execute(
        select(active.c.priority, func.count()).group_by(active.c.priority)
    ):
        by_priority[InvestigationPriority(priority)] = count

    archived = (
        db.scalar(select(func.count()).select_from(base).where(base.c.archived_at.is_not(None)))
        or 0
    )
    return InvestigationStats(
        total_active=sum(by_status.values()),
        by_status=by_status,
        by_priority=by_priority,
        archived=archived,
    )


# --- Commands ----------------------------------------------------------------------------


def create(db: Session, user: User, data: InvestigationCreate) -> Investigation:
    now = utc_now()
    investigation = Investigation(
        case_reference=_next_case_reference(db, now.year),
        title=data.title,
        description=data.description,
        investigation_type=data.investigation_type,
        priority=data.priority,
        status=InvestigationStatus.OPEN,
        owner_id=user.id,  # Always the authenticated user, never client-supplied.
        created_at=now,
        updated_at=now,
    )
    db.add(investigation)
    db.flush()
    audit.record(
        db,
        AuditAction.INVESTIGATION_CREATED,
        actor=user,
        investigation_id=investigation.id,
        details={
            "case_reference": investigation.case_reference,
            "title": investigation.title,
            "investigation_type": investigation.investigation_type,
            "priority": investigation.priority,
            "status": investigation.status,
        },
    )
    db.commit()
    db.refresh(investigation)
    return investigation


def _ensure_not_archived(investigation: Investigation) -> None:
    if investigation.is_archived:
        raise ConflictError(
            "This investigation is archived and read-only. Restore it before making changes.",
            code="investigation_archived",
        )


def update_investigation(
    db: Session, user: User, investigation_id: uuid.UUID, data: InvestigationUpdate
) -> Investigation:
    investigation = get_for_user(db, user, investigation_id)
    _ensure_not_archived(investigation)

    requested = data.changes()
    changes: dict[str, dict[str, Any]] = {
        field: {"from": getattr(investigation, field), "to": value}
        for field, value in requested.items()
        if getattr(investigation, field) != value
    }
    if not changes:
        return investigation

    status_change = changes.pop("status", None)
    if status_change is not None:
        current: InvestigationStatus = status_change["from"]
        target: InvestigationStatus = status_change["to"]
        if target not in STATUS_TRANSITIONS[current]:
            allowed = ", ".join(s.value for s in allowed_transitions(investigation)) or "none"
            raise ConflictError(
                f"Cannot change status from '{current.value}' to '{target.value}'. "
                f"Allowed: {allowed}.",
                code="invalid_status_transition",
            )

    # A closed investigation is read-only unless this same request reopens it.
    remains_closed = investigation.status == InvestigationStatus.CLOSED and (
        status_change is None or status_change["to"] == InvestigationStatus.CLOSED
    )
    if changes and remains_closed:
        raise ConflictError(
            "This investigation is closed. Reopen it before editing its details.",
            code="investigation_closed",
        )

    for field, change in changes.items():
        setattr(investigation, field, change["to"])
    if status_change is not None:
        investigation.status = status_change["to"]
    investigation.updated_at = utc_now()

    if changes:
        audit.record(
            db,
            AuditAction.INVESTIGATION_UPDATED,
            actor=user,
            investigation_id=investigation.id,
            details={"changes": changes},
        )
    if status_change is not None:
        audit.record(
            db,
            AuditAction.INVESTIGATION_STATUS_CHANGED,
            actor=user,
            investigation_id=investigation.id,
            details={"from": status_change["from"], "to": status_change["to"]},
        )
    db.commit()
    db.refresh(investigation)
    return investigation


def archive(db: Session, user: User, investigation_id: uuid.UUID) -> Investigation:
    investigation = get_for_user(db, user, investigation_id)
    if investigation.is_archived:
        raise ConflictError("This investigation is already archived.", code="already_archived")
    if investigation.status != InvestigationStatus.CLOSED:
        raise ConflictError(
            "Only closed investigations can be archived. Close it first.",
            code="investigation_not_closed",
        )
    now = utc_now()
    investigation.archived_at = now
    investigation.archived_by_id = user.id
    investigation.updated_at = now
    audit.record(
        db, AuditAction.INVESTIGATION_ARCHIVED, actor=user, investigation_id=investigation.id
    )
    db.commit()
    db.refresh(investigation)
    return investigation


def restore(db: Session, user: User, investigation_id: uuid.UUID) -> Investigation:
    investigation = get_for_user(db, user, investigation_id)
    if not investigation.is_archived:
        raise ConflictError("This investigation is not archived.", code="not_archived")
    investigation.archived_at = None
    investigation.archived_by_id = None
    investigation.updated_at = utc_now()
    audit.record(
        db, AuditAction.INVESTIGATION_RESTORED, actor=user, investigation_id=investigation.id
    )
    db.commit()
    db.refresh(investigation)
    return investigation


def delete(db: Session, user: User, investigation_id: uuid.UUID, *, confirm_reference: str) -> None:
    investigation = get_for_user(db, user, investigation_id)
    if not user.is_admin:
        raise PermissionDeniedError(
            "Only an administrator can permanently delete an investigation."
        )
    if not investigation.is_archived:
        raise ConflictError(
            "Archive the investigation before deleting it permanently.",
            code="investigation_not_archived",
        )
    if _case_content_count(db, investigation.id):
        raise ConflictError(
            "This investigation holds evidence or analysis records and cannot be deleted. "
            "Original evidence is preserved; keep the case archived instead.",
            code="investigation_has_content",
        )
    if confirm_reference.strip() != investigation.case_reference:
        raise ConflictError(
            "Confirmation does not match the case reference.",
            code="confirmation_mismatch",
        )

    # The audit entry keeps a snapshot, because the row itself is about to disappear.
    audit.record(
        db,
        AuditAction.INVESTIGATION_DELETED,
        actor=user,
        investigation_id=investigation.id,
        details={
            "case_reference": investigation.case_reference,
            "title": investigation.title,
            "owner_id": investigation.owner_id,
            "status": investigation.status,
            "created_at": investigation.created_at,
            "archived_at": investigation.archived_at,
        },
    )
    db.delete(investigation)
    db.commit()


def case_summary(db: Session, user: User, investigation_id: uuid.UUID) -> CaseSummary:
    from app.models import (
        Evidence,
        EvidenceEvent,
        Finding,
        Hypothesis,
        IntegrityStatus,
        InvestigationNote,
        ProcessingStatus,
        Report,
    )
    from app.services.findings import unresolved_count

    investigation = get_for_user(db, user, investigation_id)

    def count(model: Any, *conditions: Any) -> int:
        statement = (
            select(func.count())
            .select_from(model)
            .where(model.investigation_id == investigation.id, *conditions)
        )
        return db.scalar(statement) or 0

    return CaseSummary(
        evidence_count=count(Evidence),
        event_count=count(EvidenceEvent),
        evidence_failed=count(Evidence, Evidence.processing_status == ProcessingStatus.FAILED),
        evidence_with_warnings=count(
            Evidence, Evidence.processing_status == ProcessingStatus.PROCESSED_WITH_WARNINGS
        ),
        integrity_problems=count(Evidence, Evidence.integrity_status != IntegrityStatus.VERIFIED),
        findings_unresolved=unresolved_count(db, investigation.id),
        findings_total=count(Finding),
        hypothesis_count=count(Hypothesis),
        note_count=count(InvestigationNote),
        report_count=count(Report),
    )
