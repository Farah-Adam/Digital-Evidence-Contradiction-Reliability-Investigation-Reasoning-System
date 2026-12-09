"""Investigation (case) endpoints. Every endpoint requires an authenticated user, and every
lookup by ID is scoped to the investigations that user may access (see the service)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUserDep, DbSession
from app.models import (
    Investigation,
    InvestigationPriority,
    InvestigationStatus,
    InvestigationType,
    User,
)
from app.schemas.audit import AuditEntry
from app.schemas.investigation import (
    ArchivedFilter,
    CaseSummary,
    InvestigationCreate,
    InvestigationDetail,
    InvestigationFilters,
    InvestigationListResponse,
    InvestigationStats,
    InvestigationSummary,
    InvestigationUpdate,
    SortOrder,
)
from app.services import audit as audit_service
from app.services import investigations as service

router = APIRouter(prefix="/investigations", tags=["investigations"])


def _detail(user: User, investigation: Investigation) -> InvestigationDetail:
    summary = InvestigationSummary.model_validate(investigation)
    return InvestigationDetail(
        **summary.model_dump(),
        description=investigation.description,
        allowed_status_transitions=service.allowed_transitions(investigation),
        permissions=service.permissions_for(user, investigation),
    )


@router.get("", response_model=InvestigationListResponse)
def list_investigations(
    user: CurrentUserDep,
    db: DbSession,
    status_filter: Annotated[list[InvestigationStatus] | None, Query(alias="status")] = None,
    priority: Annotated[list[InvestigationPriority] | None, Query()] = None,
    investigation_type: Annotated[list[InvestigationType] | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    archived: ArchivedFilter = "exclude",
    sort: SortOrder = "updated_desc",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> InvestigationListResponse:
    filters = InvestigationFilters(
        status=status_filter or [],
        priority=priority or [],
        investigation_type=investigation_type or [],
        q=q.strip() if q and q.strip() else None,
        archived=archived,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    items, total = service.list_for_user(db, user, filters)
    return InvestigationListResponse(
        items=[InvestigationSummary.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/stats", response_model=InvestigationStats)
def investigation_stats(user: CurrentUserDep, db: DbSession) -> InvestigationStats:
    return service.stats_for_user(db, user)


@router.post("", response_model=InvestigationDetail, status_code=status.HTTP_201_CREATED)
def create_investigation(
    body: InvestigationCreate, user: CurrentUserDep, db: DbSession
) -> InvestigationDetail:
    return _detail(user, service.create(db, user, body))


@router.get("/{investigation_id}", response_model=InvestigationDetail)
def get_investigation(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> InvestigationDetail:
    return _detail(user, service.get_for_user(db, user, investigation_id))


@router.patch("/{investigation_id}", response_model=InvestigationDetail)
def update_investigation(
    investigation_id: uuid.UUID,
    body: InvestigationUpdate,
    user: CurrentUserDep,
    db: DbSession,
) -> InvestigationDetail:
    return _detail(user, service.update_investigation(db, user, investigation_id, body))


@router.post("/{investigation_id}/archive", response_model=InvestigationDetail)
def archive_investigation(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> InvestigationDetail:
    return _detail(user, service.archive(db, user, investigation_id))


@router.post("/{investigation_id}/restore", response_model=InvestigationDetail)
def restore_investigation(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> InvestigationDetail:
    return _detail(user, service.restore(db, user, investigation_id))


@router.delete("/{investigation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_investigation(
    investigation_id: uuid.UUID,
    user: CurrentUserDep,
    db: DbSession,
    confirm_reference: Annotated[str, Query(min_length=1, max_length=40)],
) -> Response:
    service.delete(db, user, investigation_id, confirm_reference=confirm_reference)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{investigation_id}/summary", response_model=CaseSummary)
def investigation_summary(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> CaseSummary:
    return service.case_summary(db, user, investigation_id)


@router.get("/{investigation_id}/audit", response_model=list[AuditEntry])
def investigation_audit(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> list[AuditEntry]:
    investigation = service.get_for_user(db, user, investigation_id)
    entries = audit_service.list_for_investigation(db, investigation.id)
    return [AuditEntry.model_validate(entry) for entry in entries]
