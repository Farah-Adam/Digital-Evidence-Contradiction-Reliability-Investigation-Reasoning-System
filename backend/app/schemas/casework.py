import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.models import HypothesisStatus, LinkRole, LinkTarget, NoteKind
from app.schemas.common import StrictRequest, UserSummary, reject_control_chars, reject_line_breaks

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=300),
    reject_control_chars,
    reject_line_breaks,
]
LongText = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=20_000), reject_control_chars
]
Rationale = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=5_000),
    reject_control_chars,
]
NoteBody = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000),
    reject_control_chars,
]


# --- Hypotheses ---------------------------------------------------------------------------


class HypothesisCreate(StrictRequest):
    title: Title
    description: LongText = ""
    alternative_explanations: LongText = ""


class HypothesisUpdate(StrictRequest):
    title: Title | None = None
    description: LongText | None = None
    alternative_explanations: LongText | None = None
    assessment: LongText | None = None
    status: HypothesisStatus | None = None
    revision_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2_000)] = ""

    @model_validator(mode="after")
    def _no_nulls(self) -> "HypothesisUpdate":
        for name in self.model_fields_set - {"revision_note"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class LinkCreate(StrictRequest):
    role: LinkRole
    target_type: LinkTarget
    target_id: uuid.UUID
    rationale: Rationale


class LinkRead(BaseModel):
    id: uuid.UUID
    role: LinkRole
    target_type: LinkTarget
    target_id: uuid.UUID
    target_label: str
    target_detail: str
    evidence_ids: list[uuid.UUID]
    rationale: str
    created_by: UserSummary
    created_at: datetime


class SupportAnalysis(BaseModel):
    """Structural observation about the links. NOT an evaluation of the hypothesis."""

    # needs_evidence | single_source | dependent_sources_only | multiple_independent_sources
    status: str
    supporting_links: int
    contradicting_links: int
    limiting_links: int
    contextual_links: int
    supporting_evidence_items: int
    independent_supporting_sources: int
    dependency_warnings: list[str]
    explanation: str


class RevisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    snapshot: dict[str, Any]
    changed_fields: list[str]
    note: str
    changed_by: UserSummary
    changed_at: datetime


class HypothesisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hypothesis_reference: str
    title: str
    status: HypothesisStatus
    updated_at: datetime
    updated_by: UserSummary


class HypothesisListItem(HypothesisSummary):
    support_status: str
    supporting_links: int
    contradicting_links: int


class HypothesisDetail(HypothesisSummary):
    description: str
    alternative_explanations: str
    assessment: str
    created_by: UserSummary
    created_at: datetime
    links: list[LinkRead]
    support: SupportAnalysis
    revisions: list[RevisionRead]
    notice: str = (
        "Hypotheses, links and assessments are investigator-authored. DCRIS does not decide "
        "whether a hypothesis is true, nor guilt, intent or attribution."
    )


# --- Notes --------------------------------------------------------------------------------


class NoteCreate(StrictRequest):
    kind: NoteKind
    body: NoteBody
    hypothesis_id: uuid.UUID | None = None


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: NoteKind
    body: str
    hypothesis_id: uuid.UUID | None
    author: UserSummary
    created_at: datetime


# --- Reports ------------------------------------------------------------------------------


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int
    report_reference: str
    generator_version: str
    sha256: str
    size_bytes: int
    contents_summary: dict[str, Any]
    generated_by: UserSummary
    generated_at: datetime


class AuditVerification(BaseModel):
    entries: int
    valid: bool
    first_invalid_index: int | None
    problem: str | None
