"""Reasoning engine endpoints: rule catalog, analysis runs, findings and their review,
evidence dependency links, and reliability assessments."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response, status

from app.analysis.engine import run_analysis
from app.analysis.rules import rule_catalog
from app.api.deps import CurrentUserDep, DbSession
from app.models import EvidenceRelationship, Finding, FindingPriority, FindingStatus, FindingType
from app.schemas.analysis import (
    AnalysisRunRead,
    EvidenceRef,
    FindingDetail,
    FindingEventRef,
    FindingListResponse,
    FindingReviewRead,
    FindingReviewRequest,
    FindingSummary,
    RelationshipCreate,
    RelationshipRead,
    ReliabilityAssessmentCreate,
    ReliabilityAssessmentRead,
    ReliabilityOverview,
    ReliabilitySuggestion,
)
from app.services import findings as service
from app.services.findings import FindingFilters

router = APIRouter(tags=["analysis"])


@router.get("/analysis/rules")
def list_rules(_user: CurrentUserDep) -> list[dict[str, Any]]:
    """Every rule's ID, version, inputs, method, conditions, output and limitations."""
    from app.services.casework import R4

    return [
        *rule_catalog(),
        {
            **R4,
            "definitions": [
                {
                    "id": "R4.no-supporting-evidence",
                    "title": "Hypothesis has no supporting evidence",
                    "key": "hypothesis",
                },
                {
                    "id": "R4.no-independent-support",
                    "title": "Supporting evidence is all mutually dependent",
                    "key": "hypothesis",
                },
            ],
        },
    ]


@router.post(
    "/investigations/{investigation_id}/analysis",
    response_model=AnalysisRunRead,
    status_code=status.HTTP_201_CREATED,
)
def start_analysis(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> AnalysisRunRead:
    return AnalysisRunRead.model_validate(run_analysis(db, user, investigation_id))


@router.get(
    "/investigations/{investigation_id}/analysis/runs", response_model=list[AnalysisRunRead]
)
def analysis_runs(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> list[AnalysisRunRead]:
    return [
        AnalysisRunRead.model_validate(r) for r in service.list_runs(db, user, investigation_id)
    ]


@router.get("/investigations/{investigation_id}/findings", response_model=FindingListResponse)
def list_findings(
    investigation_id: uuid.UUID,
    user: CurrentUserDep,
    db: DbSession,
    status_filter: Annotated[list[FindingStatus] | None, Query(alias="status")] = None,
    finding_type: Annotated[list[FindingType] | None, Query()] = None,
    priority: Annotated[list[FindingPriority] | None, Query()] = None,
    rule_id: Annotated[str | None, Query(pattern=r"^R\d{1,2}$")] = None,
    evidence_id: uuid.UUID | None = None,
    include_retired: bool = True,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> FindingListResponse:
    filters = FindingFilters(
        status=status_filter,
        finding_type=[t.value for t in finding_type] if finding_type else None,
        priority=[p.value for p in priority] if priority else None,
        rule_id=rule_id,
        evidence_id=evidence_id,
        include_retired=include_retired,
        q=q.strip() if q and q.strip() else None,
    )
    items = service.list_findings(db, user, investigation_id, filters)
    return FindingListResponse(
        items=[FindingSummary.model_validate(f) for f in items], total=len(items)
    )


def _detail(db: DbSession, finding: Finding) -> FindingDetail:
    events, missing = service.finding_events(db, finding)
    evidence = service.finding_evidence(db, finding)
    names = {e.id: (e.evidence_reference, e.original_filename) for e in evidence}
    summary = FindingSummary.model_validate(finding).model_dump()
    return FindingDetail(
        **summary,
        explanation=finding.explanation,
        observed=finding.observed,
        event_ids=finding.event_ids,
        hypothesis_id=finding.hypothesis_id,
        limitations=finding.limitations,
        uncertainty=finding.uncertainty,
        possible_explanations=finding.possible_explanations,
        resolution_note=finding.resolution_note,
        first_detected_run_id=finding.first_detected_run_id,
        last_detected_run_id=finding.last_detected_run_id,
        events=[
            FindingEventRef(
                id=e.id,
                evidence_id=e.evidence_id,
                evidence_reference=names.get(e.evidence_id, (e.evidence.evidence_reference, ""))[0],
                evidence_filename=e.evidence.original_filename,
                source_record_ref=e.source_record_ref,
                raw_record=e.raw_record,
                event_type=e.event_type,
                timestamp_original=e.timestamp_original,
                timestamp_utc=e.timestamp_utc,
                ts_earliest=e.ts_earliest,
                ts_latest=e.ts_latest,
                timezone_basis=e.timezone_basis,
                timezone_assumption=e.timezone_assumption,
                clock_uncertainty_seconds=e.clock_uncertainty_seconds,
                actor=e.actor,
                device=e.device,
                source_ip=e.source_ip,
                target=e.target,
                session_id=e.session_id,
                correlation_id=e.correlation_id,
            )
            for e in events
        ],
        evidence=[
            EvidenceRef(
                id=e.id,
                evidence_reference=e.evidence_reference,
                original_filename=e.original_filename,
                sha256=e.sha256,
            )
            for e in evidence
        ],
        reviews=[FindingReviewRead.model_validate(r) for r in service.finding_reviews(db, finding)],
        missing_event_ids=missing,
    )


@router.get("/findings/{finding_id}", response_model=FindingDetail)
def get_finding(finding_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> FindingDetail:
    return _detail(db, service.get_finding_for_user(db, user, finding_id))


@router.post("/findings/{finding_id}/reviews", response_model=FindingDetail)
def review_finding(
    finding_id: uuid.UUID, body: FindingReviewRequest, user: CurrentUserDep, db: DbSession
) -> FindingDetail:
    return _detail(db, service.review_finding(db, user, finding_id, body))


# --- Evidence relationships ----------------------------------------------------------------


def _relationship(link: EvidenceRelationship, refs: dict[uuid.UUID, str]) -> RelationshipRead:
    read = RelationshipRead.model_validate(link)
    read.source_reference = refs.get(link.source_evidence_id, "")
    read.related_reference = refs.get(link.related_evidence_id, "")
    return read


@router.get(
    "/investigations/{investigation_id}/evidence-relationships",
    response_model=list[RelationshipRead],
)
def list_relationships(
    investigation_id: uuid.UUID,
    user: CurrentUserDep,
    db: DbSession,
    evidence_id: uuid.UUID | None = None,
) -> list[RelationshipRead]:
    links = service.list_relationships(db, user, investigation_id, evidence_id)
    refs = service.evidence_references(db, investigation_id)
    return [_relationship(link, refs) for link in links]


@router.post(
    "/investigations/{investigation_id}/evidence-relationships",
    response_model=RelationshipRead,
    status_code=status.HTTP_201_CREATED,
)
def create_relationship(
    investigation_id: uuid.UUID, body: RelationshipCreate, user: CurrentUserDep, db: DbSession
) -> RelationshipRead:
    link = service.create_relationship(db, user, investigation_id, body)
    return _relationship(link, service.evidence_references(db, investigation_id))


@router.delete("/evidence-relationships/{relationship_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_relationship(
    relationship_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> Response:
    service.delete_relationship(db, user, relationship_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Reliability --------------------------------------------------------------------------


@router.get("/evidence/{evidence_id}/reliability", response_model=ReliabilityOverview)
def reliability(evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> ReliabilityOverview:
    evidence, history = service.reliability_history(db, user, evidence_id)
    items = [ReliabilityAssessmentRead.model_validate(a) for a in history]
    return ReliabilityOverview(
        evidence_id=evidence.id, current=items[0] if items else None, history=items
    )


@router.post(
    "/evidence/{evidence_id}/reliability",
    response_model=ReliabilityAssessmentRead,
    status_code=status.HTTP_201_CREATED,
)
def assess_reliability(
    evidence_id: uuid.UUID, body: ReliabilityAssessmentCreate, user: CurrentUserDep, db: DbSession
) -> ReliabilityAssessmentRead:
    return ReliabilityAssessmentRead.model_validate(
        service.create_assessment(db, user, evidence_id, body)
    )


@router.get("/evidence/{evidence_id}/reliability/suggestion", response_model=ReliabilitySuggestion)
def reliability_suggestion(
    evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> ReliabilitySuggestion:
    evidence, dims, links = service.suggest_reliability(db, user, evidence_id)
    refs = service.evidence_references(db, evidence.investigation_id)
    return ReliabilitySuggestion(
        evidence_id=evidence.id,
        dimensions=dims,
        dependency_links=[_relationship(link, refs) for link in links],
    )
