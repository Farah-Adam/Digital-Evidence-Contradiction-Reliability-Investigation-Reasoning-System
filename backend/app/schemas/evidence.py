import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models import EvidenceSourceType, IntegrityStatus, ProcessingStatus
from app.normalization.timestamps import format_offset, parse_offset
from app.schemas.common import StrictRequest, UserSummary, reject_control_chars

MAX_CLOCK_UNCERTAINTY_SECONDS = 86_400.0

Notes = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=10_000), reject_control_chars
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=5_000), reject_control_chars
]


def _offset_minutes(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    return parse_offset(value)


class EvidenceIntakeMetadata(BaseModel):
    """Investigator-supplied intake metadata (sent as query parameters with the upload)."""

    source_type: EvidenceSourceType
    description: Description = ""
    provenance_notes: Notes = ""
    # Applied only to timestamps that carry no offset. Fixed offsets only (no DST rules).
    utc_offset: str | None = None
    # Known maximum clock error of the source. Omit if unknown: unknown is not zero.
    clock_uncertainty_seconds: float | None = Field(
        default=None, ge=0, le=MAX_CLOCK_UNCERTAINTY_SECONDS
    )

    @field_validator("utc_offset")
    @classmethod
    def _valid_offset(cls, value: str | None) -> str | None:
        _offset_minutes(value)
        return value.strip() if value and value.strip() else None

    @property
    def utc_offset_minutes(self) -> int | None:
        return _offset_minutes(self.utc_offset)


class EvidenceMetadataUpdate(StrictRequest):
    """Corrections to intake metadata. The original file itself can never be changed."""

    description: Description | None = None
    provenance_notes: Notes | None = None
    utc_offset: str | None = None
    clock_uncertainty_seconds: float | None = Field(
        default=None, ge=0, le=MAX_CLOCK_UNCERTAINTY_SECONDS
    )

    @field_validator("utc_offset")
    @classmethod
    def _valid_offset(cls, value: str | None) -> str | None:
        _offset_minutes(value)
        return value.strip() if value and value.strip() else None


class EvidenceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    investigation_id: uuid.UUID
    evidence_reference: str
    original_filename: str
    source_type: EvidenceSourceType
    size_bytes: int
    sha256: str
    integrity_status: IntegrityStatus
    processing_status: ProcessingStatus
    event_count: int
    warning_count: int
    uploaded_by: UserSummary
    uploaded_at: datetime


class EvidenceDetail(EvidenceSummary):
    file_extension: str
    declared_media_type: str | None
    description: str
    provenance_notes: str
    declared_utc_offset: str | None
    clock_uncertainty_seconds: float | None
    last_verified_at: datetime
    parser_name: str | None
    parser_version: str | None
    processed_at: datetime | None
    rejected_record_count: int
    parse_warnings: list[str]
    parse_error: str | None
    storage_area: str = "original (read-only, outside any web root)"

    @classmethod
    def from_model(cls, evidence: Any) -> "EvidenceDetail":
        data = EvidenceSummary.model_validate(evidence).model_dump()
        minutes = evidence.declared_utc_offset_minutes
        return cls(
            **data,
            file_extension=evidence.file_extension,
            declared_media_type=evidence.declared_media_type,
            description=evidence.description,
            provenance_notes=evidence.provenance_notes,
            declared_utc_offset=format_offset(minutes) if minutes is not None else None,
            clock_uncertainty_seconds=evidence.clock_uncertainty_seconds,
            last_verified_at=evidence.last_verified_at,
            parser_name=evidence.parser_name,
            parser_version=evidence.parser_version,
            processed_at=evidence.processed_at,
            rejected_record_count=evidence.rejected_record_count,
            parse_warnings=evidence.parse_warnings,
            parse_error=evidence.parse_error,
        )


class IntegrityCheckResult(BaseModel):
    evidence_id: uuid.UUID
    status: IntegrityStatus
    expected_sha256: str
    computed_sha256: str | None
    checked_at: datetime


class EvidencePreview(BaseModel):
    """Decoded text of the original, for display only (never rendered as HTML)."""

    text: str
    truncated: bool
    total_bytes: int


class EvidenceEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    record_index: int
    source_record_ref: str
    event_type: str | None
    timestamp_original: str | None
    timestamp_utc: datetime | None
    ts_earliest: datetime | None
    ts_latest: datetime | None
    timezone_basis: str
    precision_seconds: float | None
    clock_uncertainty_seconds: float | None
    actor: str | None
    device: str | None
    source_ip: str | None
    target: str | None
    session_id: str | None
    correlation_id: str | None
    warning_count: int = 0


class EvidenceEventDetail(EvidenceEventSummary):
    investigation_id: uuid.UUID
    raw_record: str
    timezone_assumption: str | None
    timestamp_quality: str
    attributes: dict[str, Any]
    warnings: list[str]
    parser_version: str
    created_at: datetime
    evidence_reference: str
    evidence_filename: str
    evidence_source_type: EvidenceSourceType


class EventListResponse(BaseModel):
    items: list[EvidenceEventSummary]
    total: int
    limit: int
    offset: int


def format_declared_offset(minutes: int | None) -> str | None:
    return format_offset(minutes) if minutes is not None else None
