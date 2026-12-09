"""Append-only, hash-chained audit log of important user and system actions.

Each entry stores ``entry_hash = SHA-256(canonical JSON of its content + prev_hash)``, so
any edit, deletion or reordering of past entries breaks verification
(``python -m app.cli verify-audit``). On PostgreSQL a trigger also rejects UPDATE/DELETE.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.types import JSONType, UTCDateTime, utc_now
from app.models.user import User


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_investigation_id_occurred_at", "investigation_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    # Null for unauthenticated events (e.g. a failed sign-in).
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), default=None, index=True
    )
    action: Mapped[str] = mapped_column(String(64))
    # Deliberately NOT a foreign key: the history must survive deletion of the investigation.
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    details: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    chain_index: Mapped[int] = mapped_column(Integer, unique=True)
    prev_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    entry_hash: Mapped[str] = mapped_column(String(64))

    actor: Mapped[User | None] = relationship(lazy="joined")
