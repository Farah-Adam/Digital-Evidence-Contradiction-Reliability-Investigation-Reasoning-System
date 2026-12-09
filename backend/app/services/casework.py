"""Hypothesis workspace, structured notes, and rule R4 (unsupported claims)."""

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analysis.model import Candidate, DependencyGroups
from app.core.errors import ConflictError, NotFoundError
from app.models import (
    Evidence,
    EvidenceEvent,
    Finding,
    FindingPriority,
    FindingType,
    Hypothesis,
    HypothesisLink,
    HypothesisRevision,
    InvestigationNote,
    LinkRole,
    LinkTarget,
    User,
)
from app.models.types import utc_now
from app.schemas.casework import HypothesisCreate, HypothesisUpdate, LinkCreate, NoteCreate
from app.services import audit
from app.services import investigations as investigation_service
from app.services.audit import AuditAction

_HYPOTHESIS_FIELDS = ("title", "description", "alternative_explanations", "assessment", "status")


# --- Hypotheses ---------------------------------------------------------------------------


def get_hypothesis_for_user(db: Session, user: User, hypothesis_id: uuid.UUID) -> Hypothesis:
    hypothesis = db.scalar(
        select(Hypothesis).where(
            Hypothesis.id == hypothesis_id,
            Hypothesis.investigation_id.in_(investigation_service.accessible_ids(user)),
        )
    )
    if hypothesis is None:
        raise NotFoundError("Hypothesis not found.")
    return hypothesis


def list_hypotheses(db: Session, user: User, investigation_id: uuid.UUID) -> Sequence[Hypothesis]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    return db.scalars(
        select(Hypothesis)
        .where(Hypothesis.investigation_id == investigation.id)
        .order_by(Hypothesis.sequence_number)
    ).all()


def create_hypothesis(
    db: Session, user: User, investigation_id: uuid.UUID, data: HypothesisCreate
) -> Hypothesis:
    investigation = investigation_service.get_writable_for_user(
        db, user, investigation_id, for_update=True
    )
    number = (
        db.scalar(
            select(func.max(Hypothesis.sequence_number)).where(
                Hypothesis.investigation_id == investigation.id
            )
        )
        or 0
    ) + 1
    now = utc_now()
    hypothesis = Hypothesis(
        investigation_id=investigation.id,
        sequence_number=number,
        hypothesis_reference=f"{investigation.case_reference}-H{number:02d}",
        title=data.title,
        description=data.description,
        alternative_explanations=data.alternative_explanations,
        created_by_id=user.id,
        updated_by_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(hypothesis)
    db.flush()
    audit.record(
        db,
        AuditAction.HYPOTHESIS_CREATED,
        actor=user,
        investigation_id=investigation.id,
        details={
            "hypothesis_id": hypothesis.id,
            "reference": hypothesis.hypothesis_reference,
            "title": data.title,
        },
    )
    db.commit()
    db.refresh(hypothesis)
    return hypothesis


def _snapshot(hypothesis: Hypothesis) -> dict[str, Any]:
    return {
        name: (getattr(hypothesis, name).value if name == "status" else getattr(hypothesis, name))
        for name in _HYPOTHESIS_FIELDS
    } | {
        "updated_at": hypothesis.updated_at.isoformat(),
        "updated_by_id": str(hypothesis.updated_by_id),
    }


def update_hypothesis(
    db: Session, user: User, hypothesis_id: uuid.UUID, data: HypothesisUpdate
) -> Hypothesis:
    hypothesis = get_hypothesis_for_user(db, user, hypothesis_id)
    investigation_service.get_writable_for_user(db, user, hypothesis.investigation_id)
    changed = [
        name
        for name in sorted(data.model_fields_set - {"revision_note"})
        if getattr(hypothesis, name) != getattr(data, name)
    ]
    if not changed:
        return hypothesis
    db.add(
        HypothesisRevision(
            investigation_id=hypothesis.investigation_id,
            hypothesis_id=hypothesis.id,
            snapshot=_snapshot(hypothesis),
            changed_fields=changed,
            note=data.revision_note,
            changed_by_id=user.id,
        )
    )
    previous_status = hypothesis.status
    for name in changed:
        setattr(hypothesis, name, getattr(data, name))
    hypothesis.updated_by_id = user.id
    hypothesis.updated_at = utc_now()
    audit.record(
        db,
        AuditAction.HYPOTHESIS_UPDATED,
        actor=user,
        investigation_id=hypothesis.investigation_id,
        details={
            "hypothesis_id": hypothesis.id,
            "reference": hypothesis.hypothesis_reference,
            "changed_fields": changed,
            "status": {"from": previous_status, "to": hypothesis.status}
            if "status" in changed
            else None,
            "revision_note": data.revision_note,
        },
    )
    db.commit()
    db.refresh(hypothesis)
    return hypothesis


# --- Links --------------------------------------------------------------------------------


def _resolve_target(
    db: Session, investigation_id: uuid.UUID, target_type: LinkTarget, target_id: uuid.UUID
) -> Evidence | EvidenceEvent | Finding:
    """The target must belong to the same case; anything else is reported as not found."""
    item: Evidence | EvidenceEvent | Finding | None
    if target_type == LinkTarget.EVIDENCE:
        item = db.scalar(
            select(Evidence).where(
                Evidence.id == target_id, Evidence.investigation_id == investigation_id
            )
        )
    elif target_type == LinkTarget.EVENT:
        item = db.scalar(
            select(EvidenceEvent).where(
                EvidenceEvent.id == target_id, EvidenceEvent.investigation_id == investigation_id
            )
        )
    else:
        item = db.scalar(
            select(Finding).where(
                Finding.id == target_id, Finding.investigation_id == investigation_id
            )
        )
    if item is None:
        raise NotFoundError(f"{target_type.value.capitalize()} not found in this investigation.")
    return item


def add_link(db: Session, user: User, hypothesis_id: uuid.UUID, data: LinkCreate) -> HypothesisLink:
    hypothesis = get_hypothesis_for_user(db, user, hypothesis_id)
    investigation_service.get_writable_for_user(db, user, hypothesis.investigation_id)
    _resolve_target(db, hypothesis.investigation_id, data.target_type, data.target_id)
    link = HypothesisLink(
        investigation_id=hypothesis.investigation_id,
        hypothesis_id=hypothesis.id,
        role=data.role,
        target_type=data.target_type,
        target_key=str(data.target_id),
        evidence_id=data.target_id if data.target_type == LinkTarget.EVIDENCE else None,
        event_id=data.target_id if data.target_type == LinkTarget.EVENT else None,
        finding_id=data.target_id if data.target_type == LinkTarget.FINDING else None,
        rationale=data.rationale,
        created_by_id=user.id,
    )
    db.add(link)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError(
            "This item is already linked in this role.", code="duplicate_link"
        ) from None
    audit.record(
        db,
        AuditAction.HYPOTHESIS_LINK_ADDED,
        actor=user,
        investigation_id=hypothesis.investigation_id,
        details={
            "hypothesis_id": hypothesis.id,
            "reference": hypothesis.hypothesis_reference,
            "link_id": link.id,
            "role": data.role,
            "target_type": data.target_type,
            "target_id": data.target_id,
            "rationale": data.rationale,
        },
    )
    db.commit()
    db.refresh(link)
    return link


def remove_link(db: Session, user: User, hypothesis_id: uuid.UUID, link_id: uuid.UUID) -> None:
    hypothesis = get_hypothesis_for_user(db, user, hypothesis_id)
    investigation_service.get_writable_for_user(db, user, hypothesis.investigation_id)
    link = db.scalar(
        select(HypothesisLink).where(
            HypothesisLink.id == link_id, HypothesisLink.hypothesis_id == hypothesis.id
        )
    )
    if link is None:
        raise NotFoundError("Link not found.")
    audit.record(
        db,
        AuditAction.HYPOTHESIS_LINK_REMOVED,
        actor=user,
        investigation_id=hypothesis.investigation_id,
        details={
            "hypothesis_id": hypothesis.id,
            "reference": hypothesis.hypothesis_reference,
            "link_id": link.id,
            "role": link.role,
            "target_type": link.target_type,
            "target_id": link.target_key,
            "rationale": link.rationale,
        },
    )
    db.delete(link)
    db.commit()


def hypothesis_links(db: Session, hypothesis_id: uuid.UUID) -> Sequence[HypothesisLink]:
    return db.scalars(
        select(HypothesisLink)
        .where(HypothesisLink.hypothesis_id == hypothesis_id)
        .order_by(HypothesisLink.created_at)
    ).all()


def hypothesis_revisions(db: Session, hypothesis_id: uuid.UUID) -> Sequence[HypothesisRevision]:
    return db.scalars(
        select(HypothesisRevision)
        .where(HypothesisRevision.hypothesis_id == hypothesis_id)
        .order_by(HypothesisRevision.changed_at.desc())
    ).all()


@dataclass
class ResolvedLink:
    link: HypothesisLink
    label: str
    detail: str
    evidence_ids: list[uuid.UUID]


def resolve_links(db: Session, links: Sequence[HypothesisLink]) -> list[ResolvedLink]:
    resolved = []
    for link in links:
        if link.evidence_id:
            evidence = db.get_one(Evidence, link.evidence_id)
            resolved.append(
                ResolvedLink(
                    link, evidence.evidence_reference, evidence.original_filename, [evidence.id]
                )
            )
        elif link.event_id:
            event = db.get_one(EvidenceEvent, link.event_id)
            resolved.append(
                ResolvedLink(
                    link,
                    f"{event.evidence.evidence_reference} {event.source_record_ref}",
                    f"{event.event_type or 'event'} at "
                    f"{event.timestamp_original or 'unknown time'}",
                    [event.evidence_id],
                )
            )
        elif link.finding_id:
            finding = db.get_one(Finding, link.finding_id)
            resolved.append(
                ResolvedLink(
                    link,
                    finding.finding_reference,
                    f"{finding.title} [{finding.status.value}]",
                    [uuid.UUID(e) for e in finding.evidence_ids],
                )
            )
    return resolved


def support_analysis(
    db: Session, investigation_id: uuid.UUID, resolved: list[ResolvedLink]
) -> dict[str, Any]:
    """Counts what is linked and how many *independent* sources support it (dependency links
    collapse into one source). Purely structural; it does not judge the hypothesis."""
    from app.analysis.engine import load_dependency_links

    groups = DependencyGroups(load_dependency_links(db, investigation_id))
    roles = Counter(r.link.role for r in resolved)
    supporting = sorted(
        {str(e) for r in resolved if r.link.role == LinkRole.SUPPORTING for e in r.evidence_ids}
    )
    independent = groups.independent_groups(supporting) if supporting else 0
    warnings = []
    for i, a in enumerate(supporting):
        for b in supporting[i + 1 :]:
            if groups.related(a, b):
                warnings.append(
                    "Supporting evidence items are linked as dependent; they count as one source."
                )
                break
        if warnings:
            break
    if not supporting:
        status = "needs_evidence"
        explanation = "No supporting evidence is linked. Unsupported does not mean false."
    elif len(supporting) > 1 and independent == 1:
        status = "dependent_sources_only"
        explanation = (
            f"{len(supporting)} supporting items are linked, but they are mutually dependent, "
            "so they do not independently corroborate each other."
        )
    elif independent == 1:
        status = "single_source"
        explanation = "Support comes from a single evidence source."
    else:
        status = "multiple_independent_sources"
        explanation = (
            f"Support comes from {independent} sources not linked as dependent. Independence is "
            "only as complete as the recorded dependency links."
        )
    return {
        "status": status,
        "supporting_links": roles[LinkRole.SUPPORTING],
        "contradicting_links": roles[LinkRole.CONTRADICTING],
        "limiting_links": roles[LinkRole.LIMITING],
        "contextual_links": roles[LinkRole.CONTEXTUAL],
        "supporting_evidence_items": len(supporting),
        "independent_supporting_sources": independent,
        "dependency_warnings": warnings,
        "explanation": explanation,
    }


# --- R4: unsupported claims (registered with the analysis engine) ----------------------------

R4 = {
    "id": "R4",
    "name": "Claim lacks adequate support",
    "version": "1.0.0",
    "description": (
        "Flags investigator hypotheses that have no supporting evidence link, or whose "
        "supporting evidence comes only from mutually dependent sources."
    ),
    "required_input": "Hypotheses, their links, and evidence dependency links.",
    "comparison_method": "Counts supporting links and independent dependency groups.",
    "conditions": [
        "No supporting link: 'needs evidence'.",
        "Two or more supporting items that are all mutually dependent: 'no independent support'.",
    ],
    "output": "unsupported_claim (needs evidence). It never marks a hypothesis false.",
    "limitations": [
        "Checks the presence and independence of links, not their quality or relevance.",
        "A single-source hypothesis is not flagged; the investigator must judge sufficiency.",
    ],
}


def evaluate_r4(db: Session, investigation_id: uuid.UUID) -> list[Candidate]:
    candidates = []
    hypotheses = db.scalars(
        select(Hypothesis)
        .where(Hypothesis.investigation_id == investigation_id)
        .order_by(Hypothesis.sequence_number)
    ).all()
    for hypothesis in hypotheses:
        support = support_analysis(
            db, investigation_id, resolve_links(db, hypothesis_links(db, hypothesis.id))
        )
        if support["status"] not in ("needs_evidence", "dependent_sources_only"):
            continue
        none = support["status"] == "needs_evidence"
        candidates.append(
            Candidate(
                rule_id="R4",
                rule_version=str(R4["version"]),
                definition_id="R4.no-supporting-evidence" if none else "R4.no-independent-support",
                finding_type=FindingType.UNSUPPORTED_CLAIM,
                priority=FindingPriority.MEDIUM,
                title=(
                    f"{hypothesis.hypothesis_reference} needs evidence: "
                    + ("no supporting evidence linked" if none else "support is not independent")
                ),
                explanation=(
                    f'Hypothesis {hypothesis.hypothesis_reference} ("{hypothesis.title}") '
                    + (
                        "has no supporting evidence linked. "
                        if none
                        else f"is supported by {support['supporting_evidence_items']} items that "
                        "are linked as dependent on each other. "
                    )
                    + "This flags missing support only; it does not mean the hypothesis is false."
                ),
                fingerprint_key=f"{hypothesis.id}",
                observed=support,
                evidence_ids=[],
                limitations=[str(item) for item in R4["limitations"]],
                uncertainty="",
                possible_explanations=[
                    "Relevant evidence exists but has not been linked yet.",
                    "The hypothesis is an early lead that still needs collection.",
                ],
                hypothesis_id=hypothesis.id,
            )
        )
    return candidates


# --- Notes --------------------------------------------------------------------------------


def list_notes(db: Session, user: User, investigation_id: uuid.UUID) -> Sequence[InvestigationNote]:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    return db.scalars(
        select(InvestigationNote)
        .where(InvestigationNote.investigation_id == investigation.id)
        .order_by(InvestigationNote.created_at.desc(), InvestigationNote.id)
    ).all()


def add_note(
    db: Session, user: User, investigation_id: uuid.UUID, data: NoteCreate
) -> InvestigationNote:
    investigation = investigation_service.get_for_user(db, user, investigation_id)
    if investigation.is_archived:  # notes remain possible on closed cases (e.g. a conclusion)
        raise ConflictError(
            "This investigation is archived and read-only.", code="investigation_archived"
        )
    if data.hypothesis_id is not None:
        exists = db.scalar(
            select(Hypothesis.id).where(
                Hypothesis.id == data.hypothesis_id, Hypothesis.investigation_id == investigation.id
            )
        )
        if exists is None:
            raise NotFoundError("Hypothesis not found in this investigation.")
    note = InvestigationNote(
        investigation_id=investigation.id,
        kind=data.kind,
        body=data.body,
        hypothesis_id=data.hypothesis_id,
        author_id=user.id,
    )
    db.add(note)
    db.flush()
    audit.record(
        db,
        AuditAction.NOTE_ADDED,
        actor=user,
        investigation_id=investigation.id,
        details={"note_id": note.id, "kind": data.kind, "hypothesis_id": data.hypothesis_id},
    )
    db.commit()
    db.refresh(note)
    return note
