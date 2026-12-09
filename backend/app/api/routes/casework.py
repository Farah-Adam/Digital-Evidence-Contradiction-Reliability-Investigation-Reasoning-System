"""Hypotheses, notes, reports, and audit-chain verification."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUserDep, DbSession
from app.core.errors import PermissionDeniedError
from app.models import Hypothesis
from app.schemas.casework import (
    AuditVerification,
    HypothesisCreate,
    HypothesisDetail,
    HypothesisListItem,
    HypothesisUpdate,
    LinkCreate,
    LinkRead,
    NoteCreate,
    NoteRead,
    ReportRead,
    RevisionRead,
    SupportAnalysis,
)
from app.schemas.common import UserSummary
from app.services import audit as audit_service
from app.services import casework as service
from app.services import reports as report_service

router = APIRouter(tags=["casework"])

# Reports are frozen documents: render inline only inside a strict sandbox (no scripts, no
# network, no forms), or download as an attachment.
REPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; sandbox"


def _detail(db: DbSession, hypothesis: Hypothesis) -> HypothesisDetail:
    resolved = service.resolve_links(db, service.hypothesis_links(db, hypothesis.id))
    return HypothesisDetail(
        id=hypothesis.id,
        hypothesis_reference=hypothesis.hypothesis_reference,
        title=hypothesis.title,
        status=hypothesis.status,
        updated_at=hypothesis.updated_at,
        updated_by=UserSummary.model_validate(hypothesis.updated_by),
        description=hypothesis.description,
        alternative_explanations=hypothesis.alternative_explanations,
        assessment=hypothesis.assessment,
        created_by=UserSummary.model_validate(hypothesis.created_by),
        created_at=hypothesis.created_at,
        links=[
            LinkRead(
                id=r.link.id,
                role=r.link.role,
                target_type=r.link.target_type,
                target_id=uuid.UUID(r.link.target_key),
                target_label=r.label,
                target_detail=r.detail,
                evidence_ids=r.evidence_ids,
                rationale=r.link.rationale,
                created_by=UserSummary.model_validate(r.link.created_by),
                created_at=r.link.created_at,
            )
            for r in resolved
        ],
        support=SupportAnalysis(
            **service.support_analysis(db, hypothesis.investigation_id, resolved)
        ),
        revisions=[
            RevisionRead.model_validate(r) for r in service.hypothesis_revisions(db, hypothesis.id)
        ],
    )


@router.get(
    "/investigations/{investigation_id}/hypotheses", response_model=list[HypothesisListItem]
)
def list_hypotheses(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> list[HypothesisListItem]:
    items = []
    for h in service.list_hypotheses(db, user, investigation_id):
        resolved = service.resolve_links(db, service.hypothesis_links(db, h.id))
        support = service.support_analysis(db, h.investigation_id, resolved)
        items.append(
            HypothesisListItem(
                id=h.id,
                hypothesis_reference=h.hypothesis_reference,
                title=h.title,
                status=h.status,
                updated_at=h.updated_at,
                updated_by=UserSummary.model_validate(h.updated_by),
                support_status=support["status"],
                supporting_links=support["supporting_links"],
                contradicting_links=support["contradicting_links"],
            )
        )
    return items


@router.post(
    "/investigations/{investigation_id}/hypotheses",
    response_model=HypothesisDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_hypothesis(
    investigation_id: uuid.UUID, body: HypothesisCreate, user: CurrentUserDep, db: DbSession
) -> HypothesisDetail:
    return _detail(db, service.create_hypothesis(db, user, investigation_id, body))


@router.get("/hypotheses/{hypothesis_id}", response_model=HypothesisDetail)
def get_hypothesis(
    hypothesis_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> HypothesisDetail:
    return _detail(db, service.get_hypothesis_for_user(db, user, hypothesis_id))


@router.patch("/hypotheses/{hypothesis_id}", response_model=HypothesisDetail)
def update_hypothesis(
    hypothesis_id: uuid.UUID, body: HypothesisUpdate, user: CurrentUserDep, db: DbSession
) -> HypothesisDetail:
    return _detail(db, service.update_hypothesis(db, user, hypothesis_id, body))


@router.post(
    "/hypotheses/{hypothesis_id}/links",
    response_model=HypothesisDetail,
    status_code=status.HTTP_201_CREATED,
)
def add_link(
    hypothesis_id: uuid.UUID, body: LinkCreate, user: CurrentUserDep, db: DbSession
) -> HypothesisDetail:
    service.add_link(db, user, hypothesis_id, body)
    return _detail(db, service.get_hypothesis_for_user(db, user, hypothesis_id))


@router.delete("/hypotheses/{hypothesis_id}/links/{link_id}", response_model=HypothesisDetail)
def remove_link(
    hypothesis_id: uuid.UUID, link_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> HypothesisDetail:
    service.remove_link(db, user, hypothesis_id, link_id)
    return _detail(db, service.get_hypothesis_for_user(db, user, hypothesis_id))


# --- Notes --------------------------------------------------------------------------------


@router.get("/investigations/{investigation_id}/notes", response_model=list[NoteRead])
def list_notes(investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> list[NoteRead]:
    return [NoteRead.model_validate(n) for n in service.list_notes(db, user, investigation_id)]


@router.post(
    "/investigations/{investigation_id}/notes",
    response_model=NoteRead,
    status_code=status.HTTP_201_CREATED,
)
def add_note(
    investigation_id: uuid.UUID, body: NoteCreate, user: CurrentUserDep, db: DbSession
) -> NoteRead:
    return NoteRead.model_validate(service.add_note(db, user, investigation_id, body))


# --- Reports ------------------------------------------------------------------------------


@router.get("/investigations/{investigation_id}/reports", response_model=list[ReportRead])
def list_reports(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> list[ReportRead]:
    return [
        ReportRead.model_validate(r)
        for r in report_service.list_reports(db, user, investigation_id)
    ]


@router.post(
    "/investigations/{investigation_id}/reports",
    response_model=ReportRead,
    status_code=status.HTTP_201_CREATED,
)
def generate_report(investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> ReportRead:
    return ReportRead.model_validate(report_service.generate(db, user, investigation_id))


@router.get("/reports/{report_id}", response_model=ReportRead)
def get_report(report_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> ReportRead:
    return ReportRead.model_validate(report_service.get_report_for_user(db, user, report_id))


@router.get("/reports/{report_id}/html")
def report_html(
    report_id: uuid.UUID, user: CurrentUserDep, db: DbSession, download: bool = False
) -> Response:
    report = report_service.open_report(db, user, report_id, download=download)
    disposition = "attachment" if download else "inline"
    return Response(
        content=report.content_html.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'{disposition}; filename="{report.report_reference}.html"',
            "Content-Security-Policy": REPORT_CSP,
            "X-Report-SHA256": report.sha256,
        },
    )


# --- Audit chain --------------------------------------------------------------------------


@router.get("/audit/verify", response_model=AuditVerification)
def verify_audit(user: CurrentUserDep, db: DbSession) -> AuditVerification:
    if not user.is_admin:
        raise PermissionDeniedError("Only an administrator can verify the audit chain.")
    result = audit_service.verify_chain(db)
    return AuditVerification(
        entries=result.entries,
        valid=result.valid,
        first_invalid_index=result.first_invalid_index,
        problem=result.problem,
    )
