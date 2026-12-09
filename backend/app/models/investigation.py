"""Investigation (case) entity and its reference-number counter."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.types import UTCDateTime, utc_now
from app.models.user import User, enum_column, in_check


class InvestigationStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    CLOSED = "closed"


class InvestigationPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class InvestigationType(StrEnum):
    UNAUTHORIZED_ACCESS = "unauthorized_access"
    DATA_EXFILTRATION = "data_exfiltration"
    ACCOUNT_COMPROMISE = "account_compromise"
    MALWARE = "malware"
    INSIDER_THREAT = "insider_threat"
    FRAUD = "fraud"
    POLICY_VIOLATION = "policy_violation"
    OTHER = "other"


# Allowed lifecycle transitions. A closed case can only be reopened (to In progress);
# nothing returns to Open once work has started.
STATUS_TRANSITIONS: dict[InvestigationStatus, frozenset[InvestigationStatus]] = {
    InvestigationStatus.OPEN: frozenset(
        {InvestigationStatus.IN_PROGRESS, InvestigationStatus.ON_HOLD, InvestigationStatus.CLOSED}
    ),
    InvestigationStatus.IN_PROGRESS: frozenset(
        {InvestigationStatus.ON_HOLD, InvestigationStatus.CLOSED}
    ),
    InvestigationStatus.ON_HOLD: frozenset(
        {InvestigationStatus.IN_PROGRESS, InvestigationStatus.CLOSED}
    ),
    InvestigationStatus.CLOSED: frozenset({InvestigationStatus.IN_PROGRESS}),
}


class Investigation(Base):
    __tablename__ = "investigations"
    __table_args__ = (
        CheckConstraint(in_check("status", InvestigationStatus), name="status"),
        CheckConstraint(in_check("priority", InvestigationPriority), name="priority"),
        CheckConstraint(
            in_check("investigation_type", InvestigationType), name="investigation_type"
        ),
        Index("ix_investigations_owner_id_updated_at", "owner_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Human-readable, server-generated, never reused (e.g. DF-2026-0001).
    case_reference: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    investigation_type: Mapped[InvestigationType] = mapped_column(
        enum_column(InvestigationType, "investigation_type")
    )
    priority: Mapped[InvestigationPriority] = mapped_column(
        enum_column(InvestigationPriority, "investigation_priority")
    )
    status: Mapped[InvestigationStatus] = mapped_column(
        enum_column(InvestigationStatus, "investigation_status"),
        default=InvestigationStatus.OPEN,
        index=True,
    )
    # Users are deactivated, never deleted, so RESTRICT protects case ownership history.
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, index=True)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    archived_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), default=None
    )

    owner: Mapped[User] = relationship(foreign_keys=[owner_id], lazy="joined")

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None


class CaseReferenceCounter(Base):
    """Per-year counter for case references. Only ever increments, so a reference that
    belonged to a deleted investigation is never handed out again."""

    __tablename__ = "case_reference_counters"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    last_value: Mapped[int] = mapped_column(Integer, default=0)
