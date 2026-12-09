import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models import InvestigationPriority, InvestigationStatus, InvestigationType
from app.schemas.common import (
    StrictRequest,
    UserSummary,
    reject_control_chars,
    reject_line_breaks,
)

TITLE_MIN = 3
TITLE_MAX = 200
DESCRIPTION_MAX = 10_000

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=TITLE_MIN, max_length=TITLE_MAX),
    reject_control_chars,
    reject_line_breaks,
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=DESCRIPTION_MAX),
    reject_control_chars,
]


class InvestigationCreate(StrictRequest):
    """The owner is always the authenticated user and the status always starts as Open;
    neither can be supplied by the client."""

    title: Title
    description: Description = ""
    investigation_type: InvestigationType
    priority: InvestigationPriority = InvestigationPriority.MEDIUM


class InvestigationUpdate(StrictRequest):
    """Partial update. Fields that are present must not be null."""

    title: Title | None = None
    description: Description | None = None
    investigation_type: InvestigationType | None = None
    priority: InvestigationPriority | None = None
    status: InvestigationStatus | None = None

    @model_validator(mode="after")
    def _no_explicit_nulls(self) -> "InvestigationUpdate":
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self

    def changes(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.model_fields_set}


class InvestigationPermissions(BaseModel):
    """What the current user may do. Informational for the UI; the server enforces it."""

    can_edit: bool
    can_change_status: bool
    can_archive: bool
    can_restore: bool
    can_delete: bool


class InvestigationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_reference: str
    title: str
    investigation_type: InvestigationType
    priority: InvestigationPriority
    status: InvestigationStatus
    owner: UserSummary
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    is_archived: bool


class InvestigationDetail(InvestigationSummary):
    description: str
    allowed_status_transitions: list[InvestigationStatus]
    permissions: InvestigationPermissions


class InvestigationListResponse(BaseModel):
    items: list[InvestigationSummary]
    total: int
    limit: int
    offset: int


class InvestigationStats(BaseModel):
    """Counts over the active (non-archived) investigations the user can access."""

    total_active: int
    by_status: dict[InvestigationStatus, int]
    by_priority: dict[InvestigationPriority, int]
    archived: int


ArchivedFilter = Literal["exclude", "include", "only"]
SortOrder = Literal["updated_desc", "created_desc", "reference_asc"]


class InvestigationFilters(BaseModel):
    status: list[InvestigationStatus] = Field(default_factory=list)
    priority: list[InvestigationPriority] = Field(default_factory=list)
    investigation_type: list[InvestigationType] = Field(default_factory=list)
    q: str | None = None
    archived: ArchivedFilter = "exclude"
    sort: SortOrder = "updated_desc"
    limit: int = 25
    offset: int = 0


class CaseSummary(BaseModel):
    """Counts of the case's contents (only what exists; nothing is estimated)."""

    evidence_count: int
    event_count: int
    evidence_failed: int
    evidence_with_warnings: int
    integrity_problems: int
    findings_unresolved: int
    findings_total: int
    hypothesis_count: int
    note_count: int
    report_count: int
