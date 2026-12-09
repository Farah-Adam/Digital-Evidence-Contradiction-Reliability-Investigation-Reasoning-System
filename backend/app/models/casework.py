"""Phase C: investigator hypotheses, structured notes, and generated reports.

Everything here is investigator-authored (hypotheses, links, notes, conclusions) or a frozen
snapshot (reports). Nothing is generated as a verdict by the system."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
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


class HypothesisStatus(StrEnum):
    """Set only by the investigator. 'Supported'/'not supported' record the investigator's
    assessment of the linked evidence, not a determination of fact."""

    OPEN = "open"
    UNDER_EVALUATION = "under_evaluation"
    INVESTIGATOR_SUPPORTED = "investigator_supported"
    INVESTIGATOR_NOT_SUPPORTED = "investigator_not_supported"
    INCONCLUSIVE = "inconclusive"


class LinkRole(StrEnum):
    SUPPORTING = "supporting"
    CONTRADICTING = "contradicting"
    LIMITING = "limiting"
    CONTEXTUAL = "contextual"


class LinkTarget(StrEnum):
    EVIDENCE = "evidence"
    EVENT = "event"
    FINDING = "finding"


class NoteKind(StrEnum):
    OBSERVATION = "observation"
    QUESTION = "question"
    DECISION = "decision"
    CONCLUSION = "conclusion"  # an investigator conclusion, never an automated one


class Hypothesis(Base):
    __tablename__ = "hypotheses"
    __table_args__ = (
        CheckConstraint(in_check("status", HypothesisStatus), name="status"),
        UniqueConstraint("investigation_id", "sequence_number", name="uq_hypotheses_sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT"), index=True
    )
    sequence_number: Mapped[int] = mapped_column(Integer)
    hypothesis_reference: Mapped[str] = mapped_column(String(40), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    alternative_explanations: Mapped[str] = mapped_column(Text, default="")
    assessment: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[HypothesisStatus] = mapped_column(
        enum_column(HypothesisStatus, "hypothesis_status"), default=HypothesisStatus.OPEN
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    created_by: Mapped[User] = relationship(foreign_keys=[created_by_id], lazy="joined")
    updated_by: Mapped[User] = relationship(foreign_keys=[updated_by_id], lazy="joined")


class HypothesisLink(Base):
    """An investigator-asserted relationship between a hypothesis and one item of record."""

    __tablename__ = "hypothesis_links"
    __table_args__ = (
        CheckConstraint(in_check("role", LinkRole), name="role"),
        CheckConstraint(in_check("target_type", LinkTarget), name="target_type"),
        CheckConstraint(
            "(CASE WHEN evidence_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN event_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN finding_id IS NULL THEN 0 ELSE 1 END) = 1",
            name="exactly_one_target",
        ),
        UniqueConstraint(
            "hypothesis_id", "role", "target_type", "target_key", name="uq_hypothesis_links_target"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    hypothesis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="RESTRICT"), index=True
    )
    role: Mapped[LinkRole] = mapped_column(enum_column(LinkRole, "hypothesis_link_role"))
    target_type: Mapped[LinkTarget] = mapped_column(
        enum_column(LinkTarget, "hypothesis_link_target")
    )
    # The linked item's ID as text, for the uniqueness constraint across target types.
    target_key: Mapped[str] = mapped_column(String(36))
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence_items.id", ondelete="RESTRICT"), default=None
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence_events.id", ondelete="RESTRICT"), default=None
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("findings.id", ondelete="RESTRICT"), default=None
    )
    rationale: Mapped[str] = mapped_column(Text)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    created_by: Mapped[User] = relationship(lazy="joined")


class HypothesisRevision(Base):
    """Snapshot of a hypothesis *before* each change: its assessment history."""

    __tablename__ = "hypothesis_revisions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    hypothesis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="RESTRICT"), index=True
    )
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType)
    changed_fields: Mapped[list[str]] = mapped_column(JSONType, default=list)
    note: Mapped[str] = mapped_column(Text, default="")
    changed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    changed_by: Mapped[User] = relationship(lazy="joined")


class InvestigationNote(Base):
    """Append-only investigator note. Corrections are made by adding a new note."""

    __tablename__ = "investigation_notes"
    __table_args__ = (
        CheckConstraint(in_check("kind", NoteKind), name="kind"),
        Index(
            "ix_investigation_notes_investigation_id_created_at", "investigation_id", "created_at"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    kind: Mapped[NoteKind] = mapped_column(enum_column(NoteKind, "note_kind"))
    body: Mapped[str] = mapped_column(Text)
    hypothesis_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="RESTRICT"), default=None
    )
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    author: Mapped[User] = relationship(lazy="joined")


class Report(Base):
    """An immutable, versioned report snapshot. Its SHA-256 lets readers verify a copy."""

    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("investigation_id", "version", name="uq_reports_version"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column(Integer)
    report_reference: Mapped[str] = mapped_column(String(40), unique=True)
    generator_version: Mapped[str] = mapped_column(String(16))
    content_html: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    contents_summary: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    generated_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    generated_by: Mapped[User] = relationship(lazy="joined")
