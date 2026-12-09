"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.analysis import (
    RELIABILITY_DIMENSIONS,
    STATUSES_REQUIRING_NOTE,
    AnalysisRun,
    EvidenceRelationship,
    Finding,
    FindingPriority,
    FindingReview,
    FindingStatus,
    FindingType,
    RelationshipType,
    ReliabilityAssessment,
)
from app.models.audit import AuditLog
from app.models.base import Base
from app.models.casework import (
    Hypothesis,
    HypothesisLink,
    HypothesisRevision,
    HypothesisStatus,
    InvestigationNote,
    LinkRole,
    LinkTarget,
    NoteKind,
    Report,
)
from app.models.evidence import (
    Evidence,
    EvidenceEvent,
    EvidenceSourceType,
    IntegrityStatus,
    ProcessingStatus,
)
from app.models.investigation import (
    STATUS_TRANSITIONS,
    CaseReferenceCounter,
    Investigation,
    InvestigationPriority,
    InvestigationStatus,
    InvestigationType,
)
from app.models.user import User, UserRole, UserSession

# Tables whose rows belong to an investigation; deleting a case requires all to be empty.
CASE_CONTENT_MODELS = (
    Evidence,
    EvidenceEvent,
    AnalysisRun,
    Finding,
    FindingReview,
    EvidenceRelationship,
    ReliabilityAssessment,
    Hypothesis,
    HypothesisLink,
    HypothesisRevision,
    InvestigationNote,
    Report,
)

__all__ = [
    "CASE_CONTENT_MODELS",
    "RELIABILITY_DIMENSIONS",
    "STATUSES_REQUIRING_NOTE",
    "STATUS_TRANSITIONS",
    "AnalysisRun",
    "AuditLog",
    "Base",
    "CaseReferenceCounter",
    "Evidence",
    "EvidenceEvent",
    "EvidenceRelationship",
    "EvidenceSourceType",
    "Finding",
    "FindingPriority",
    "FindingReview",
    "FindingStatus",
    "FindingType",
    "Hypothesis",
    "HypothesisLink",
    "HypothesisRevision",
    "HypothesisStatus",
    "IntegrityStatus",
    "Investigation",
    "InvestigationNote",
    "InvestigationPriority",
    "InvestigationStatus",
    "InvestigationType",
    "LinkRole",
    "LinkTarget",
    "NoteKind",
    "ProcessingStatus",
    "RelationshipType",
    "ReliabilityAssessment",
    "Report",
    "User",
    "UserRole",
    "UserSession",
]
