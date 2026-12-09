"""Phase B: analysis runs, automated finding candidates and their human review, evidence
dependency links, and qualitative reliability assessments."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.types import JSONType, UTCDateTime, utc_now
from app.models.user import User, enum_column, in_check


class FindingStatus(StrEnum):
    UNRESOLVED = "unresolved"
    UNDER_INVESTIGATION = "under_investigation"
    EXPLAINED = "explained"
    CONFIRMED_CONFLICT = "confirmed_conflict"
    DISMISSED = "dismissed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


# Statuses that close or dismiss a finding require a resolution note.
STATUSES_REQUIRING_NOTE = frozenset(
    {
        FindingStatus.EXPLAINED,
        FindingStatus.CONFIRMED_CONFLICT,
        FindingStatus.DISMISSED,
        FindingStatus.INSUFFICIENT_EVIDENCE,
    }
)


class FindingType(StrEnum):
    TEMPORAL_ORDERING_CONFLICT = "temporal_ordering_conflict"
    TEMPORAL_ORDERING_INDETERMINATE = "temporal_ordering_indeterminate"
    ATTRIBUTE_CONFLICT = "attribute_conflict"
    EVIDENCE_DEPENDENCY = "evidence_dependency"
    UNSUPPORTED_CLAIM = "unsupported_claim"


class FindingPriority(StrEnum):
    """Investigative priority (what to review first), not a measure of proof."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class RelationshipType(StrEnum):
    DUPLICATE_OF = "duplicate_of"  # same content, e.g. a second export of the same records
    DERIVED_FROM = "derived_from"  # produced from the related item (conversion, extract)
    SHARED_SOURCE = "shared_source"  # both originate from the same system/collection
    DEPENDENT_ON = "dependent_on"  # records rely on the related item (e.g. forwarded logs)


class ProvenanceLevel(StrEnum):
    DOCUMENTED = "documented"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class IntegrityLevel(StrEnum):
    VERIFIED = "verified"
    NOT_VERIFIED = "not_verified"
    UNKNOWN = "unknown"


class CompletenessLevel(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class TimestampQualityLevel(StrEnum):
    KNOWN = "known"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"


class ContextLevel(StrEnum):
    SUFFICIENT = "sufficient"
    LIMITED = "limited"
    UNKNOWN = "unknown"


class CorroborationLevel(StrEnum):
    INDEPENDENT = "independent"
    POSSIBLY_DEPENDENT = "possibly_dependent"
    NONE = "none"
    UNKNOWN = "unknown"


RELIABILITY_DIMENSIONS: dict[str, type[StrEnum]] = {
    "provenance": ProvenanceLevel,
    "integrity": IntegrityLevel,
    "completeness": CompletenessLevel,
    "timestamp_quality": TimestampQualityLevel,
    "context": ContextLevel,
    "corroboration": CorroborationLevel,
}


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        UniqueConstraint("investigation_id", "sequence_number", name="uq_analysis_runs_sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    sequence_number: Mapped[int] = mapped_column(Integer)
    started_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    completed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    rule_versions: Mapped[dict[str, str]] = mapped_column(JSONType, default=dict)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)

    started_by: Mapped[User] = relationship(lazy="joined")


class Finding(Base):
    """An automated finding *candidate*. Never a conclusion: its status records the
    investigator's review, and the automated content is kept separate from that review."""

    __tablename__ = "findings"
    __table_args__ = (
        CheckConstraint(in_check("status", FindingStatus), name="status"),
        CheckConstraint(in_check("finding_type", FindingType), name="finding_type"),
        CheckConstraint(in_check("priority", FindingPriority), name="priority"),
        UniqueConstraint("investigation_id", "fingerprint", name="uq_findings_fingerprint"),
        UniqueConstraint("investigation_id", "sequence_number", name="uq_findings_sequence"),
        Index("ix_findings_investigation_id_status", "investigation_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    sequence_number: Mapped[int] = mapped_column(Integer)
    finding_reference: Mapped[str] = mapped_column(String(40), unique=True)
    fingerprint: Mapped[str] = mapped_column(String(64))

    # --- Automated content (rewritten on each run that still detects it) ---
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[str] = mapped_column(String(16))
    definition_id: Mapped[str] = mapped_column(String(64))
    finding_type: Mapped[FindingType] = mapped_column(enum_column(FindingType, "finding_type"))
    priority: Mapped[FindingPriority] = mapped_column(
        enum_column(FindingPriority, "finding_priority")
    )
    title: Mapped[str] = mapped_column(String(300))
    explanation: Mapped[str] = mapped_column(Text)
    observed: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    event_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)
    evidence_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)
    hypothesis_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    limitations: Mapped[list[str]] = mapped_column(JSONType, default=list)
    uncertainty: Mapped[str] = mapped_column(Text, default="")
    possible_explanations: Mapped[list[str]] = mapped_column(JSONType, default=list)
    still_detected: Mapped[bool] = mapped_column(Boolean, default=True)
    first_detected_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="RESTRICT")
    )
    last_detected_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    # --- Investigator review ---
    status: Mapped[FindingStatus] = mapped_column(
        enum_column(FindingStatus, "finding_status"), default=FindingStatus.UNRESOLVED
    )
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), default=None
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    resolution_note: Mapped[str | None] = mapped_column(Text, default=None)

    reviewed_by: Mapped[User | None] = relationship(lazy="joined")


class FindingReview(Base):
    """Append-only history of status changes and comments on a finding."""

    __tablename__ = "finding_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("findings.id", ondelete="RESTRICT"), index=True
    )
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    from_status: Mapped[str | None] = mapped_column(String(32), default=None)
    to_status: Mapped[str | None] = mapped_column(String(32), default=None)  # None: comment only
    note: Mapped[str] = mapped_column(Text, default="")
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    reviewer: Mapped[User] = relationship(lazy="joined")


class EvidenceRelationship(Base):
    """Investigator-declared dependency between two evidence items of the same case."""

    __tablename__ = "evidence_relationships"
    __table_args__ = (
        CheckConstraint(in_check("relationship_type", RelationshipType), name="relationship_type"),
        CheckConstraint("source_evidence_id <> related_evidence_id", name="not_self"),
        UniqueConstraint(
            "source_evidence_id",
            "related_evidence_id",
            "relationship_type",
            name="uq_evidence_relationships_pair_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT"), index=True
    )
    source_evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence_items.id", ondelete="RESTRICT")
    )
    related_evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence_items.id", ondelete="RESTRICT")
    )
    relationship_type: Mapped[RelationshipType] = mapped_column(
        enum_column(RelationshipType, "relationship_type")
    )
    rationale: Mapped[str] = mapped_column(Text)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    created_by: Mapped[User] = relationship(lazy="joined")


class ReliabilityAssessment(Base):
    """One investigator assessment of an evidence item. Append-only: the newest row is the
    current assessment; older rows are its history."""

    __tablename__ = "reliability_assessments"
    __table_args__ = (
        CheckConstraint(in_check("provenance", ProvenanceLevel), name="provenance"),
        CheckConstraint(in_check("integrity", IntegrityLevel), name="integrity"),
        CheckConstraint(in_check("completeness", CompletenessLevel), name="completeness"),
        CheckConstraint(
            in_check("timestamp_quality", TimestampQualityLevel), name="timestamp_quality"
        ),
        CheckConstraint(in_check("context", ContextLevel), name="context"),
        CheckConstraint(in_check("corroboration", CorroborationLevel), name="corroboration"),
        Index("ix_reliability_assessments_evidence_id_assessed_at", "evidence_id", "assessed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence_items.id", ondelete="RESTRICT")
    )
    provenance: Mapped[str] = mapped_column(String(32))
    integrity: Mapped[str] = mapped_column(String(32))
    completeness: Mapped[str] = mapped_column(String(32))
    timestamp_quality: Mapped[str] = mapped_column(String(32))
    context: Mapped[str] = mapped_column(String(32))
    corroboration: Mapped[str] = mapped_column(String(32))
    reasons: Mapped[dict[str, str]] = mapped_column(JSONType, default=dict)
    limitations: Mapped[str] = mapped_column(Text, default="")
    assessed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assessed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    assessed_by: Mapped[User] = relationship(lazy="joined")
