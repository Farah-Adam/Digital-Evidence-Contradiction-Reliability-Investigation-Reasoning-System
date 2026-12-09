"""Evidence and normalized-event endpoints.

Upload protocol: ``POST /api/investigations/{id}/evidence?filename=...&source_type=...``
with the raw file bytes as the request body (no multipart parser needed). Authorization and
case state are checked before the body is read; the body is streamed to a private temp file
with SHA-256 computed on the fly and the size limit enforced while streaming.
"""

import hashlib
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.api.deps import AppSettings, CurrentUserDep, DbSession, StorageDep
from app.core.errors import DomainError
from app.models import EvidenceEvent, EvidenceSourceType
from app.normalization.events import timestamp_quality
from app.schemas.evidence import (
    MAX_CLOCK_UNCERTAINTY_SECONDS,
    EventListResponse,
    EvidenceDetail,
    EvidenceEventDetail,
    EvidenceEventSummary,
    EvidenceIntakeMetadata,
    EvidenceMetadataUpdate,
    EvidencePreview,
    EvidenceSummary,
    IntegrityCheckResult,
)
from app.services import evidence as service
from app.services.evidence import EventFilters, StagedUpload

router = APIRouter(tags=["evidence"])


class PayloadTooLargeError(DomainError):
    status_code = 413
    default_code = "file_too_large"


def _event_summary(event: EvidenceEvent) -> EvidenceEventSummary:
    summary = EvidenceEventSummary.model_validate(event)
    summary.warning_count = len(event.warnings or [])
    return summary


@router.post(
    "/investigations/{investigation_id}/evidence",
    response_model=EvidenceDetail,
    status_code=status.HTTP_201_CREATED,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def upload_evidence(
    investigation_id: uuid.UUID,
    request: Request,
    user: CurrentUserDep,
    db: DbSession,
    storage: StorageDep,
    settings: AppSettings,
    filename: Annotated[str, Query(min_length=1, max_length=1024)],
    source_type: EvidenceSourceType,
    description: Annotated[str, Query(max_length=5_000)] = "",
    provenance_notes: Annotated[str, Query(max_length=10_000)] = "",
    utc_offset: Annotated[str | None, Query(max_length=16)] = None,
    clock_uncertainty_seconds: Annotated[
        float | None, Query(ge=0, le=MAX_CLOCK_UNCERTAINTY_SECONDS)
    ] = None,
) -> EvidenceDetail:
    try:
        metadata = EvidenceIntakeMetadata(
            source_type=source_type,
            description=description,
            provenance_notes=provenance_notes,
            utc_offset=utc_offset,
            clock_uncertainty_seconds=clock_uncertainty_seconds,
        )
    except ValidationError as exc:
        # Report like any other query-parameter validation failure (422), never as a 500.
        raise RequestValidationError(
            [{**error, "loc": ("query", *error["loc"])} for error in exc.errors()]
        ) from exc
    # Cheap checks first: access, case state, file type, declared size.
    await run_in_threadpool(service.check_can_upload, db, user, investigation_id)
    service.supported_extension(service.sanitize_filename(filename))
    limit = settings.max_upload_bytes
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise PayloadTooLargeError(f"The file exceeds the {limit // (1024 * 1024)} MiB limit.")

    with storage.temporary_upload() as (handle, temp_path):
        digest = hashlib.sha256()
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise PayloadTooLargeError(
                    f"The file exceeds the {limit // (1024 * 1024)} MiB limit."
                )
            digest.update(chunk)
            handle.write(chunk)
        handle.flush()
        handle.close()
        staged = StagedUpload(
            temp_path=temp_path,
            size_bytes=size,
            sha256=digest.hexdigest(),
            declared_media_type=(request.headers.get("content-type") or "")[:127] or None,
        )
        evidence = await run_in_threadpool(
            service.intake, db, storage, user, investigation_id, filename, metadata, staged
        )
    return EvidenceDetail.from_model(evidence)


@router.get("/investigations/{investigation_id}/evidence", response_model=list[EvidenceSummary])
def list_evidence(
    investigation_id: uuid.UUID, user: CurrentUserDep, db: DbSession
) -> list[EvidenceSummary]:
    items = service.list_for_investigation(db, user, investigation_id)
    return [EvidenceSummary.model_validate(item) for item in items]


@router.get("/evidence/{evidence_id}", response_model=EvidenceDetail)
def get_evidence(evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> EvidenceDetail:
    return EvidenceDetail.from_model(service.get_for_user(db, user, evidence_id))


@router.patch("/evidence/{evidence_id}", response_model=EvidenceDetail)
def update_evidence_metadata(
    evidence_id: uuid.UUID,
    body: EvidenceMetadataUpdate,
    user: CurrentUserDep,
    db: DbSession,
    storage: StorageDep,
) -> EvidenceDetail:
    return EvidenceDetail.from_model(service.update_metadata(db, storage, user, evidence_id, body))


@router.post("/evidence/{evidence_id}/verify", response_model=IntegrityCheckResult)
def verify_evidence(
    evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession, storage: StorageDep
) -> IntegrityCheckResult:
    evidence, computed = service.verify_integrity(db, storage, user, evidence_id)
    return IntegrityCheckResult(
        evidence_id=evidence.id,
        status=evidence.integrity_status,
        expected_sha256=evidence.sha256,
        computed_sha256=computed,
        checked_at=evidence.last_verified_at,
    )


@router.post("/evidence/{evidence_id}/process", response_model=EvidenceDetail)
def process_evidence(
    evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession, storage: StorageDep
) -> EvidenceDetail:
    return EvidenceDetail.from_model(service.reprocess(db, storage, user, evidence_id))


@router.get("/evidence/{evidence_id}/preview", response_model=EvidencePreview)
def preview_evidence(
    evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession, storage: StorageDep
) -> EvidencePreview:
    text, truncated, total = service.preview(db, storage, user, evidence_id)
    return EvidencePreview(text=text, truncated=truncated, total_bytes=total)


@router.get("/evidence/{evidence_id}/download")
def download_evidence(
    evidence_id: uuid.UUID, user: CurrentUserDep, db: DbSession, storage: StorageDep
) -> Response:
    evidence, data = service.download(db, storage, user, evidence_id)
    # Always an attachment with a neutral type: the original is never rendered by the browser.
    ascii_name = evidence.original_filename.encode("ascii", "replace").decode().replace('"', "_")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_name}"',
            "X-Evidence-SHA256": evidence.sha256,
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/investigations/{investigation_id}/events", response_model=EventListResponse)
def list_events(
    investigation_id: uuid.UUID,
    user: CurrentUserDep,
    db: DbSession,
    evidence_id: uuid.UUID | None = None,
    event_type: Annotated[str | None, Query(max_length=64)] = None,
    actor: Annotated[str | None, Query(max_length=255)] = None,
    device: Annotated[str | None, Query(max_length=255)] = None,
    session_id: Annotated[str | None, Query(max_length=255)] = None,
    timezone_basis: Annotated[str | None, Query(max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    time_from: datetime | None = None,
    time_to: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> EventListResponse | JSONResponse:
    for value in (time_from, time_to):
        if value is not None and value.tzinfo is None:
            raise DomainError("time_from/time_to must include a UTC offset.", code="naive_time")
    filters = EventFilters(
        evidence_id=evidence_id,
        event_type=event_type,
        actor=actor,
        device=device,
        session_id=session_id,
        timezone_basis=timezone_basis,
        q=q.strip() if q and q.strip() else None,
        time_from=time_from,
        time_to=time_to,
        limit=limit,
        offset=offset,
    )
    items, total = service.list_events(db, user, investigation_id, filters)
    return EventListResponse(
        items=[_event_summary(item) for item in items], total=total, limit=limit, offset=offset
    )


@router.get("/events/{event_id}", response_model=EvidenceEventDetail)
def get_event(event_id: uuid.UUID, user: CurrentUserDep, db: DbSession) -> EvidenceEventDetail:
    event = service.get_event_for_user(db, user, event_id)
    summary = _event_summary(event)
    return EvidenceEventDetail(
        **summary.model_dump(),
        investigation_id=event.investigation_id,
        raw_record=event.raw_record,
        timezone_assumption=event.timezone_assumption,
        timestamp_quality=timestamp_quality(event),
        attributes=event.attributes,
        warnings=event.warnings,
        parser_version=event.parser_version,
        created_at=event.created_at,
        evidence_reference=event.evidence.evidence_reference,
        evidence_filename=event.evidence.original_filename,
        evidence_source_type=event.evidence.source_type,
    )
