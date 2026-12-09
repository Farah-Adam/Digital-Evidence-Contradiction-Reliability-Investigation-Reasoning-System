"""Finding review workflow, evidence dependency links, and reliability assessments."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, NotFoundError
from app.models import (
    STATUSES_REQUIRING_NOTE,
    AnalysisRun,
    Evidence,
    EvidenceEvent,
    EvidenceRelationship,
    Finding,
    FindingReview,
    FindingStatus,
    IntegrityStatus,
    ReliabilityAssessment,
    User,
)
from app.models.types import utc_now
from app.normalization.events import timestamp_quality
from app.schemas.analysis import (
    DimensionObservation,
    FindingReviewRequest,
    RelationshipCreate,
    ReliabilityAssessmentCreate,
)
from app.services import audit
from app.services import investigations as investigation_service
from app.services.audit import AuditAction
from app.services.evidence import get_for_user as get_evidence_for_user

# --- Findings ------------------------------------------------------------------------------


@dataclass
class FindingFilters:
    status: list[FindingStatus] | None = None
    finding_type: list[str] | None = None
    priority: list[str] | None = None
    rule_id: str | None = None
    evidence_id: uuid.UUID | None = None
    include_retired: bool = True
    q: str | None = None


def get_finding_for_user(db: Session, user: User, finding_id: uuid.UUID) -> Finding:
    finding = db.scalar(
        select(Finding).where(
            Finding.id == finding_id,
            Finding.investigation_id.in_(investigation_service.accessible_ids(user)),
        )
    )
    if finding is None:
        raise NotFoundError("Finding not found.")
    return finding


def list_findings(
    db: Session, user: User, investigation_id: uuid.UUID, filters: FindingFilters
) -> Sequence[Finding]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    statement = select(Finding).where(Finding.investigation_id == investigation.id)
    if filters.status:
        statement = statement.where(Finding.status.in_(filters.status))
    if filters.finding_type:
        statement = statement.where(Finding.finding_type.in_(filters.finding_type))
    if filters.priority:
        statement = statement.where(Finding.priority.in_(filters.priority))
    if filters.rule_id:
        statement = statement.where(Finding.rule_id == filters.rule_id)
    if not filters.include_retired:
        statement = statement.where(Finding.still_detected.is_(True))
    if filters.q:
        escaped = filters.q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        statement = statement.where(
            or_(
                Finding.title.ilike(pattern, escape="\\"),
                Finding.finding_reference.ilike(pattern, escape="\\"),
                Finding.explanation.ilike(pattern, escape="\\"),
            )
        )
    findings = db.scalars(statement.order_by(Finding.sequence_number)).all()
    if filters.evidence_id:
        wanted = str(filters.evidence_id)
        findings = [f for f in findings if wanted in f.evidence_ids]
    return findings


def finding_events(db: Session, finding: Finding) -> tuple[list[EvidenceEvent], list[str]]:
    """Referenced events (same case only). IDs that no longer resolve are reported, which can
    happen if evidence was re-processed by a parser that produced fewer records."""
    ids = []
    for raw in finding.event_ids:
        try:
            ids.append(uuid.UUID(raw))
        except ValueError:
            continue
    events = db.scalars(
        select(EvidenceEvent).where(
            EvidenceEvent.id.in_(ids), EvidenceEvent.investigation_id == finding.investigation_id
        )
    ).all()
    found = {str(e.id) for e in events}
    order = {raw: i for i, raw in enumerate(finding.event_ids)}
    return sorted(events, key=lambda e: order.get(str(e.id), 0)), [
        raw for raw in finding.event_ids if raw not in found
    ]


def finding_evidence(db: Session, finding: Finding) -> Sequence[Evidence]:
    ids = [uuid.UUID(raw) for raw in finding.evidence_ids]
    return db.scalars(
        select(Evidence)
        .where(Evidence.id.in_(ids), Evidence.investigation_id == finding.investigation_id)
        .order_by(Evidence.sequence_number)
    ).all()


def finding_reviews(db: Session, finding: Finding) -> Sequence[FindingReview]:
    return db.scalars(
        select(FindingReview)
        .where(FindingReview.finding_id == finding.id)
        .order_by(FindingReview.created_at, FindingReview.id)
    ).all()


def review_finding(
    db: Session, user: User, finding_id: uuid.UUID, data: FindingReviewRequest
) -> Finding:
    finding = get_finding_for_user(db, user, finding_id)
    investigation_service.get_writable_for_user(db, user, finding.investigation_id)
    note = data.note.strip()

    if data.status is None:
        if not note:
            raise DomainError("A comment cannot be empty.", code="empty_comment")
        db.add(
            FindingReview(
                finding_id=finding.id,
                investigation_id=finding.investigation_id,
                note=note,
                reviewer_id=user.id,
            )
        )
        audit.record(
            db,
            AuditAction.FINDING_COMMENTED,
            actor=user,
            investigation_id=finding.investigation_id,
            details={"finding_id": finding.id, "finding_reference": finding.finding_reference},
        )
        db.commit()
        db.refresh(finding)
        return finding

    if data.status == finding.status:
        raise ConflictError("The finding already has this status.", code="status_unchanged")
    if data.status in STATUSES_REQUIRING_NOTE and not note:
        raise DomainError(
            f"A resolution note is required to mark a finding '{data.status.value}'.",
            code="resolution_note_required",
        )
    previous = finding.status
    now = utc_now()
    finding.status = data.status
    finding.reviewed_by_id = user.id
    finding.reviewed_at = now
    finding.resolution_note = note or None
    db.add(
        FindingReview(
            finding_id=finding.id,
            investigation_id=finding.investigation_id,
            from_status=previous.value,
            to_status=data.status.value,
            note=note,
            reviewer_id=user.id,
            created_at=now,
        )
    )
    audit.record(
        db,
        AuditAction.FINDING_REVIEWED,
        actor=user,
        investigation_id=finding.investigation_id,
        details={
            "finding_id": finding.id,
            "finding_reference": finding.finding_reference,
            "from": previous,
            "to": data.status,
            "note": note,
        },
    )
    db.commit()
    db.refresh(finding)
    return finding


def list_runs(db: Session, user: User, investigation_id: uuid.UUID) -> Sequence[AnalysisRun]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    return db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.investigation_id == investigation.id)
        .order_by(AnalysisRun.sequence_number.desc())
        .limit(50)
    ).all()


def unresolved_count(db: Session, investigation_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Finding)
            .where(
                Finding.investigation_id == investigation_id,
                Finding.status.in_([FindingStatus.UNRESOLVED, FindingStatus.UNDER_INVESTIGATION]),
                Finding.still_detected.is_(True),
            )
        )
        or 0
    )


# --- Evidence relationships ----------------------------------------------------------------


def list_relationships(
    db: Session, user: User, investigation_id: uuid.UUID, evidence_id: uuid.UUID | None = None
) -> Sequence[EvidenceRelationship]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    statement = select(EvidenceRelationship).where(
        EvidenceRelationship.investigation_id == investigation.id
    )
    if evidence_id is not None:
        statement = statement.where(
            or_(
                EvidenceRelationship.source_evidence_id == evidence_id,
                EvidenceRelationship.related_evidence_id == evidence_id,
            )
        )
    return db.scalars(statement.order_by(EvidenceRelationship.created_at)).all()


def evidence_references(db: Session, investigation_id: uuid.UUID) -> dict[uuid.UUID, str]:
    rows = db.execute(
        select(Evidence.id, Evidence.evidence_reference).where(
            Evidence.investigation_id == investigation_id
        )
    ).all()
    return {row[0]: row[1] for row in rows}


def create_relationship(
    db: Session, user: User, investigation_id: uuid.UUID, data: RelationshipCreate
) -> EvidenceRelationship:
    investigation = investigation_service.get_writable_for_user(db, user, investigation_id)
    if data.source_evidence_id == data.related_evidence_id:
        raise DomainError("An evidence item cannot be linked to itself.", code="self_link")
    items = {
        e.id: e
        for e in db.scalars(
            select(Evidence).where(
                Evidence.id.in_([data.source_evidence_id, data.related_evidence_id]),
                Evidence.investigation_id == investigation.id,
            )
        )
    }
    if len(items) != 2:
        # Covers evidence of another (possibly inaccessible) case: never link across cases.
        raise NotFoundError("Evidence not found in this investigation.")
    link = EvidenceRelationship(
        investigation_id=investigation.id,
        source_evidence_id=data.source_evidence_id,
        related_evidence_id=data.related_evidence_id,
        relationship_type=data.relationship_type,
        rationale=data.rationale,
        created_by_id=user.id,
    )
    db.add(link)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError("This link already exists.", code="duplicate_link") from None
    audit.record(
        db,
        AuditAction.RELATIONSHIP_CREATED,
        actor=user,
        investigation_id=investigation.id,
        details={
            "relationship_id": link.id,
            "source": items[data.source_evidence_id].evidence_reference,
            "related": items[data.related_evidence_id].evidence_reference,
            "relationship_type": data.relationship_type,
            "rationale": data.rationale,
        },
    )
    db.commit()
    db.refresh(link)
    return link


def delete_relationship(db: Session, user: User, relationship_id: uuid.UUID) -> None:
    link = db.scalar(
        select(EvidenceRelationship).where(
            EvidenceRelationship.id == relationship_id,
            EvidenceRelationship.investigation_id.in_(investigation_service.accessible_ids(user)),
        )
    )
    if link is None:
        raise NotFoundError("Relationship not found.")
    investigation_service.get_writable_for_user(db, user, link.investigation_id)
    audit.record(
        db,
        AuditAction.RELATIONSHIP_REMOVED,
        actor=user,
        investigation_id=link.investigation_id,
        details={
            "relationship_id": link.id,
            "source_evidence_id": link.source_evidence_id,
            "related_evidence_id": link.related_evidence_id,
            "relationship_type": link.relationship_type,
            "rationale": link.rationale,
        },
    )
    db.delete(link)
    db.commit()


# --- Reliability ---------------------------------------------------------------------------


def reliability_history(
    db: Session, user: User, evidence_id: uuid.UUID
) -> tuple[Evidence, Sequence[ReliabilityAssessment]]:
    evidence = get_evidence_for_user(db, user, evidence_id)
    history = db.scalars(
        select(ReliabilityAssessment)
        .where(ReliabilityAssessment.evidence_id == evidence.id)
        .order_by(ReliabilityAssessment.assessed_at.desc(), ReliabilityAssessment.id)
    ).all()
    return evidence, history


def create_assessment(
    db: Session, user: User, evidence_id: uuid.UUID, data: ReliabilityAssessmentCreate
) -> ReliabilityAssessment:
    evidence = get_evidence_for_user(db, user, evidence_id)
    investigation_service.get_writable_for_user(db, user, evidence.investigation_id)
    assessment = ReliabilityAssessment(
        investigation_id=evidence.investigation_id,
        evidence_id=evidence.id,
        provenance=data.provenance.value,
        integrity=data.integrity.value,
        completeness=data.completeness.value,
        timestamp_quality=data.timestamp_quality.value,
        context=data.context.value,
        corroboration=data.corroboration.value,
        reasons=data.reasons.model_dump(),
        limitations=data.limitations,
        assessed_by_id=user.id,
    )
    db.add(assessment)
    audit.record(
        db,
        AuditAction.RELIABILITY_ASSESSED,
        actor=user,
        investigation_id=evidence.investigation_id,
        details={
            "evidence_id": evidence.id,
            "evidence_reference": evidence.evidence_reference,
            "values": {
                name: getattr(data, name).value
                for name in (
                    "provenance",
                    "integrity",
                    "completeness",
                    "timestamp_quality",
                    "context",
                    "corroboration",
                )
            },
        },
    )
    db.commit()
    db.refresh(assessment)
    return assessment


def suggest_reliability(
    db: Session, user: User, evidence_id: uuid.UUID
) -> tuple[Evidence, dict[str, DimensionObservation], Sequence[EvidenceRelationship]]:
    """Observable facts per dimension. Deliberately conservative: where the system cannot
    know (provenance quality, context, source completeness), it suggests 'unknown'."""
    evidence = get_evidence_for_user(db, user, evidence_id)
    links = list_relationships(db, user, evidence.investigation_id, evidence.id)
    events = db.scalars(select(EvidenceEvent).where(EvidenceEvent.evidence_id == evidence.id)).all()

    dims: dict[str, DimensionObservation] = {}
    dims["provenance"] = DimensionObservation(
        suggested="unknown" if not evidence.provenance_notes.strip() else "partial",
        basis=(
            "No provenance or acquisition notes were recorded at intake."
            if not evidence.provenance_notes.strip()
            else "Provenance notes exist; whether they document a complete chain of custody "
            "is an investigator judgement."
        ),
    )
    integrity_ok = evidence.integrity_status == IntegrityStatus.VERIFIED
    dims["integrity"] = DimensionObservation(
        suggested="verified" if integrity_ok else "not_verified",
        basis=(
            "Stored original matched its intake SHA-256 at "
            f"{evidence.last_verified_at.isoformat()}. "
            "This shows the file is unchanged since intake, not that it was accurate at the source."
            if integrity_ok
            else f"Last integrity check result: {evidence.integrity_status.value}."
        ),
    )
    problems = evidence.rejected_record_count + len(evidence.parse_warnings)
    dims["completeness"] = DimensionObservation(
        suggested="partial" if problems or evidence.parse_error else "unknown",
        basis=(
            f"{evidence.rejected_record_count} record(s) rejected and "
            f"{len(evidence.parse_warnings)} file-level parser warning(s)."
            if problems or evidence.parse_error
            else "The parser found no gaps, but whether the export contains every source record "
            "cannot be determined automatically."
        ),
    )
    qualities = [timestamp_quality(e) for e in events]
    if not qualities:
        ts, basis = "unknown", "No events were extracted."
    elif all(q == "known" for q in qualities):
        ts, basis = (
            "known",
            f"All {len(qualities)} events have an explicit offset and a declared clock.",
        )
    elif all(q == "unknown" for q in qualities):
        ts, basis = "unknown", "No event could be placed in time."
    else:
        counts = {q: qualities.count(q) for q in ("known", "uncertain", "unknown")}
        ts, basis = (
            "uncertain",
            (
                f"Timestamp quality per event: {counts['known']} known, {counts['uncertain']} "
                f"uncertain, {counts['unknown']} unknown."
            ),
        )
    dims["timestamp_quality"] = DimensionObservation(suggested=ts, basis=basis)
    dims["context"] = DimensionObservation(
        suggested="unknown",
        basis="Context sufficiency cannot be determined automatically.",
    )
    dims["corroboration"] = DimensionObservation(
        suggested="possibly_dependent" if links else "unknown",
        basis=(
            f"{len(links)} investigator-declared dependency link(s) involve this item."
            if links
            else "No dependency links recorded; independence of other sources is not established "
            "automatically."
        ),
    )
    return evidence, dims, links
