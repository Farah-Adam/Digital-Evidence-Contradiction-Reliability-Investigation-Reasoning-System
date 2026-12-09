"""Report generation: an immutable, versioned, hashed snapshot of the case."""

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import RelationshipType, Report, User
from app.models.types import utc_now
from app.reports.html_report import GENERATOR_VERSION, collect, render
from app.services import audit, casework
from app.services import findings as findings_service
from app.services import investigations as investigation_service
from app.services.audit import AuditAction


@dataclass
class _Relationship:
    source_reference: str
    related_reference: str
    relationship_type: RelationshipType
    rationale: str


def _hypothesis_details(
    db: Session, investigation_id: uuid.UUID, user: User
) -> dict[uuid.UUID, dict[str, Any]]:
    details = {}
    for hypothesis in casework.list_hypotheses(db, user, investigation_id):
        raw = casework.hypothesis_links(db, hypothesis.id)
        resolved = casework.resolve_links(db, raw)
        details[hypothesis.id] = {
            "links_raw": raw,
            "links": [
                {
                    "role": r.link.role.value,
                    "target_type": r.link.target_type.value,
                    "label": r.label,
                    "detail": r.detail,
                    "rationale": r.link.rationale,
                }
                for r in resolved
            ],
            "support": casework.support_analysis(db, investigation_id, resolved),
        }
    return details


def generate(db: Session, user: User, investigation_id: uuid.UUID) -> Report:
    investigation = investigation_service.get_for_user(db, user, investigation_id, for_update=True)
    if investigation.is_archived:
        raise ConflictError(
            "This investigation is archived; existing reports remain available.",
            code="investigation_archived",
        )
    version = (
        db.scalar(
            select(func.max(Report.version)).where(Report.investigation_id == investigation.id)
        )
        or 0
    ) + 1
    reference = f"{investigation.case_reference}-R{version:02d}"
    refs = findings_service.evidence_references(db, investigation.id)
    relationships = [
        _Relationship(
            refs.get(link.source_evidence_id, "?"),
            refs.get(link.related_evidence_id, "?"),
            link.relationship_type,
            link.rationale,
        )
        for link in findings_service.list_relationships(db, user, investigation.id)
    ]
    chain = audit.verify_chain(db)
    generated_at = utc_now()
    document, summary = render(
        collect(
            db,
            investigation,
            user,
            version,
            reference,
            generated_at,
            _hypothesis_details(db, investigation.id, user),
            relationships,
            {
                "entries": chain.entries,
                "valid": chain.valid,
                "first_invalid_index": chain.first_invalid_index,
                "problem": chain.problem,
            },
        )
    )
    encoded = document.encode("utf-8")
    report = Report(
        investigation_id=investigation.id,
        version=version,
        report_reference=reference,
        generator_version=GENERATOR_VERSION,
        content_html=document,
        sha256=hashlib.sha256(encoded).hexdigest(),
        size_bytes=len(encoded),
        contents_summary=summary,
        generated_by_id=user.id,
        generated_at=generated_at,
    )
    db.add(report)
    db.flush()
    audit.record(
        db,
        AuditAction.REPORT_GENERATED,
        actor=user,
        investigation_id=investigation.id,
        details={
            "report_id": report.id,
            "reference": reference,
            "version": version,
            "sha256": report.sha256,
        },
    )
    db.commit()
    db.refresh(report)
    return report


def list_reports(db: Session, user: User, investigation_id: uuid.UUID) -> Sequence[Report]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    return db.scalars(
        select(Report)
        .where(Report.investigation_id == investigation.id)
        .order_by(Report.version.desc())
    ).all()


def get_report_for_user(db: Session, user: User, report_id: uuid.UUID) -> Report:
    report = db.scalar(
        select(Report).where(
            Report.id == report_id,
            Report.investigation_id.in_(investigation_service.accessible_ids(user)),
        )
    )
    if report is None:
        raise NotFoundError("Report not found.")
    return report


def open_report(db: Session, user: User, report_id: uuid.UUID, *, download: bool) -> Report:
    report = get_report_for_user(db, user, report_id)
    if download:
        audit.record(
            db,
            AuditAction.REPORT_DOWNLOADED,
            actor=user,
            investigation_id=report.investigation_id,
            details={"report_id": report.id, "reference": report.report_reference},
        )
        db.commit()
    return report
