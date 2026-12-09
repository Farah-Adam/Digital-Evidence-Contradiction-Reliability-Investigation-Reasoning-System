"""Run the rules over a case and persist the results.

Findings are matched to earlier runs by fingerprint: a re-detected finding keeps its ID,
reference and investigator review (only its automated content is refreshed). A finding that
is no longer produced is kept and marked ``still_detected = False``; nothing a reviewer has
seen is ever deleted.
"""

import uuid
from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.analysis.model import Candidate, DependencyGroups, DependencyLink, EventView
from app.analysis.rules import R1, R2, R3, PairResult, evaluate_r1, evaluate_r2, evaluate_r3
from app.models import (
    AnalysisRun,
    Evidence,
    EvidenceEvent,
    EvidenceRelationship,
    Finding,
    User,
)
from app.models.types import utc_now
from app.services import audit
from app.services import investigations as investigation_service
from app.services.audit import AuditAction


def load_event_views(db: Session, investigation_id: uuid.UUID) -> list[EventView]:
    rows = db.execute(
        select(EvidenceEvent, Evidence.evidence_reference)
        .join(Evidence, Evidence.id == EvidenceEvent.evidence_id)
        .where(EvidenceEvent.investigation_id == investigation_id)
        .order_by(Evidence.sequence_number, EvidenceEvent.record_index)
    ).all()
    views = []
    for event, reference in rows:
        record_id = (
            event.attributes.get("record_id") if isinstance(event.attributes, dict) else None
        )
        views.append(
            EventView(
                id=str(event.id),
                evidence_id=str(event.evidence_id),
                evidence_reference=reference,
                source_record_ref=event.source_record_ref,
                event_type=event.event_type,
                timestamp_original=event.timestamp_original,
                timestamp_utc=event.timestamp_utc,
                ts_earliest=event.ts_earliest,
                ts_latest=event.ts_latest,
                timezone_basis=event.timezone_basis,
                clock_uncertainty_seconds=event.clock_uncertainty_seconds,
                actor=event.actor,
                device=event.device,
                source_ip=event.source_ip,
                target=event.target,
                session_id=event.session_id,
                correlation_id=event.correlation_id,
                record_id=str(record_id) if record_id is not None else None,
            )
        )
    return views


def load_dependency_links(db: Session, investigation_id: uuid.UUID) -> list[DependencyLink]:
    source, related = aliased(Evidence), aliased(Evidence)
    rows = db.execute(
        select(EvidenceRelationship, source.evidence_reference, related.evidence_reference)
        .join(source, source.id == EvidenceRelationship.source_evidence_id)
        .join(related, related.id == EvidenceRelationship.related_evidence_id)
        .where(EvidenceRelationship.investigation_id == investigation_id)
        .order_by(EvidenceRelationship.created_at)
    ).all()
    return [
        DependencyLink(
            id=str(link.id),
            source_evidence_id=str(link.source_evidence_id),
            related_evidence_id=str(link.related_evidence_id),
            relationship_type=link.relationship_type.value,
            rationale=link.rationale,
            source_reference=source_ref,
            related_reference=related_ref,
        )
        for link, source_ref, related_ref in rows
    ]


def evaluate(
    events: list[EventView], links: list[DependencyLink]
) -> tuple[list[Candidate], list[PairResult]]:
    """Pure evaluation of R1-R3 (used by the engine and by the offline evaluation)."""
    groups = DependencyGroups(links)
    r1, pairs = evaluate_r1(events, groups)
    return [*r1, *evaluate_r2(events, groups), *evaluate_r3(events, links)], pairs


_AUTOMATED_FIELDS = (
    "rule_version",
    "definition_id",
    "priority",
    "title",
    "explanation",
    "observed",
    "event_ids",
    "evidence_ids",
    "hypothesis_id",
    "limitations",
    "uncertainty",
    "possible_explanations",
)


def run_analysis(db: Session, user: User, investigation_id: uuid.UUID) -> AnalysisRun:
    investigation = investigation_service.get_writable_for_user(
        db, user, investigation_id, for_update=True
    )
    started = utc_now()
    events = load_event_views(db, investigation.id)
    links = load_dependency_links(db, investigation.id)
    candidates, pairs = evaluate(events, links)
    rule_versions: dict[str, str] = {
        "R1": str(R1["version"]),
        "R2": str(R2["version"]),
        "R3": str(R3["version"]),
    }
    # R4 reads hypotheses from the database, so it runs here rather than in evaluate().
    # Imported lazily: app.services.casework itself imports this module.
    from app.services.casework import R4, evaluate_r4

    candidates.extend(evaluate_r4(db, investigation.id))
    rule_versions["R4"] = str(R4["version"])

    sequence = (
        db.scalar(
            select(func.max(AnalysisRun.sequence_number)).where(
                AnalysisRun.investigation_id == investigation.id
            )
        )
        or 0
    ) + 1
    run = AnalysisRun(
        investigation_id=investigation.id,
        sequence_number=sequence,
        started_by_id=user.id,
        started_at=started,
        rule_versions=rule_versions,
        event_count=len(events),
    )
    db.add(run)
    db.flush()

    existing = {
        f.fingerprint: f
        for f in db.scalars(select(Finding).where(Finding.investigation_id == investigation.id))
    }
    next_number = (
        db.scalar(
            select(func.max(Finding.sequence_number)).where(
                Finding.investigation_id == investigation.id
            )
        )
        or 0
    )
    created = refreshed = 0
    seen: set[str] = set()
    now = utc_now()
    for candidate in candidates:
        fingerprint = candidate.fingerprint
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        finding = existing.get(fingerprint)
        if finding is None:
            next_number += 1
            finding = Finding(
                investigation_id=investigation.id,
                sequence_number=next_number,
                finding_reference=f"{investigation.case_reference}-F{next_number:03d}",
                fingerprint=fingerprint,
                rule_id=candidate.rule_id,
                finding_type=candidate.finding_type,
                first_detected_run_id=run.id,
                created_at=now,
            )
            db.add(finding)
            created += 1
        else:
            refreshed += 1
        for name in _AUTOMATED_FIELDS:
            setattr(finding, name, getattr(candidate, name))
        finding.still_detected = True
        finding.last_detected_run_id = run.id
        finding.updated_at = now

    retired = 0
    for fingerprint, finding in existing.items():
        if fingerprint not in seen and finding.still_detected:
            finding.still_detected = False
            finding.updated_at = now
            retired += 1

    classification: dict[str, dict[str, int]] = {}
    for pair in pairs:
        bucket = classification.setdefault(pair.definition_id, Counter())
        bucket[pair.result.ordering.value] += 1
    run.summary = {
        "candidates": len(seen),
        "new_findings": created,
        "refreshed_findings": refreshed,
        "no_longer_detected": retired,
        "by_type": dict(Counter(c.finding_type.value for c in candidates)),
        "r1_pair_classification": {k: dict(v) for k, v in classification.items()},
        "dependency_links": len(links),
    }
    run.completed_at = utc_now()
    audit.record(
        db,
        AuditAction.ANALYSIS_RUN,
        actor=user,
        investigation_id=investigation.id,
        details={"run_id": run.id, "sequence": sequence, **_audit_summary(run.summary)},
    )
    db.commit()
    db.refresh(run)
    return run


def _audit_summary(summary: dict[str, Any]) -> dict[str, Any]:
    keys = ("candidates", "new_findings", "refreshed_findings", "no_longer_detected")
    return {key: summary[key] for key in keys}
