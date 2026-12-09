import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models import (
    FindingPriority,
    FindingStatus,
    FindingType,
    RelationshipType,
)
from app.models.analysis import (
    CompletenessLevel,
    ContextLevel,
    CorroborationLevel,
    IntegrityLevel,
    ProvenanceLevel,
    TimestampQualityLevel,
)
from app.schemas.common import StrictRequest, UserSummary, reject_control_chars

Note = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=10_000), reject_control_chars
]
Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=2_000),
    reject_control_chars,
]


# --- Analysis runs -----------------------------------------------------------------------


class AnalysisRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sequence_number: int
    started_by: UserSummary
    started_at: datetime
    completed_at: datetime
    rule_versions: dict[str, str]
    event_count: int
    summary: dict[str, Any]


# --- Findings ----------------------------------------------------------------------------


class FindingSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    finding_reference: str
    rule_id: str
    rule_version: str
    definition_id: str
    finding_type: FindingType
    priority: FindingPriority
    title: str
    status: FindingStatus
    still_detected: bool
    evidence_ids: list[str]
    created_at: datetime
    updated_at: datetime
    reviewed_by: UserSummary | None
    reviewed_at: datetime | None


class FindingEventRef(BaseModel):
    """A referenced event, expanded so the UI can compare the source records directly."""

    id: uuid.UUID
    evidence_id: uuid.UUID
    evidence_reference: str
    evidence_filename: str
    source_record_ref: str
    raw_record: str
    event_type: str | None
    timestamp_original: str | None
    timestamp_utc: datetime | None
    ts_earliest: datetime | None
    ts_latest: datetime | None
    timezone_basis: str
    timezone_assumption: str | None
    clock_uncertainty_seconds: float | None
    actor: str | None
    device: str | None
    source_ip: str | None
    target: str | None
    session_id: str | None
    correlation_id: str | None


class EvidenceRef(BaseModel):
    id: uuid.UUID
    evidence_reference: str
    original_filename: str
    sha256: str


class FindingReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_status: str | None
    to_status: str | None
    note: str
    reviewer: UserSummary
    created_at: datetime


class FindingDetail(FindingSummary):
    explanation: str
    observed: dict[str, Any]
    event_ids: list[str]
    hypothesis_id: uuid.UUID | None
    limitations: list[str]
    uncertainty: str
    possible_explanations: list[str]
    resolution_note: str | None
    first_detected_run_id: uuid.UUID
    last_detected_run_id: uuid.UUID
    events: list[FindingEventRef] = []
    evidence: list[EvidenceRef] = []
    reviews: list[FindingReviewRead] = []
    missing_event_ids: list[str] = []
    automated_notice: str = (
        "Automated finding candidate produced by a deterministic rule. It is not a "
        "conclusion and requires investigator review."
    )


class FindingListResponse(BaseModel):
    items: list[FindingSummary]
    total: int


class FindingReviewRequest(StrictRequest):
    status: FindingStatus | None = None  # None = add a comment only
    note: Note = ""


# --- Evidence relationships ----------------------------------------------------------------


class RelationshipCreate(StrictRequest):
    source_evidence_id: uuid.UUID
    related_evidence_id: uuid.UUID
    relationship_type: RelationshipType
    rationale: Reason


class RelationshipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    investigation_id: uuid.UUID
    source_evidence_id: uuid.UUID
    related_evidence_id: uuid.UUID
    source_reference: str = ""
    related_reference: str = ""
    relationship_type: RelationshipType
    rationale: str
    created_by: UserSummary
    created_at: datetime


# --- Reliability --------------------------------------------------------------------------


class ReliabilityReasons(StrictRequest):
    """Every dimension must be explained; a value without a reason is not accepted."""

    provenance: Reason
    integrity: Reason
    completeness: Reason
    timestamp_quality: Reason
    context: Reason
    corroboration: Reason


class ReliabilityAssessmentCreate(StrictRequest):
    provenance: ProvenanceLevel
    integrity: IntegrityLevel
    completeness: CompletenessLevel
    timestamp_quality: TimestampQualityLevel
    context: ContextLevel
    corroboration: CorroborationLevel
    reasons: ReliabilityReasons
    limitations: Note = ""


class ReliabilityAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    provenance: str
    integrity: str
    completeness: str
    timestamp_quality: str
    context: str
    corroboration: str
    reasons: dict[str, str]
    limitations: str
    assessed_by: UserSummary
    assessed_at: datetime


class DimensionObservation(BaseModel):
    suggested: str
    basis: str


class ReliabilitySuggestion(BaseModel):
    """System observations to help the investigator; not an assessment."""

    evidence_id: uuid.UUID
    dimensions: dict[str, DimensionObservation]
    dependency_links: list[RelationshipRead]
    notice: str = (
        "System observations derived from intake, hashing, parsing and dependency links. "
        "They are suggestions only: the investigator decides and explains each dimension."
    )


class ReliabilityOverview(BaseModel):
    evidence_id: uuid.UUID
    current: ReliabilityAssessmentRead | None
    history: list[ReliabilityAssessmentRead]
