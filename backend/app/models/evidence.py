"""Evidence items (originals) and the normalized events derived from them."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Float,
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


class EvidenceSourceType(StrEnum):
    CLOUD_AUDIT = "cloud_audit"
    AUTHENTICATION_LOG = "authentication_log"
    ENDPOINT_LOG = "endpoint_log"
    BROWSER_HISTORY = "browser_history"
    NETWORK_LOG = "network_log"
    EMAIL = "email"
    APPLICATION_LOG = "application_log"
    OTHER = "other"


class ProcessingStatus(StrEnum):
    STORED = "stored"  # original preserved and hashed; not parsed yet
    PROCESSED = "processed"
    PROCESSED_WITH_WARNINGS = "processed_with_warnings"
    FAILED = "failed"  # the original is preserved; parsing failed


class IntegrityStatus(StrEnum):
    VERIFIED = "verified"  # stored bytes match the intake SHA-256
    MISMATCH = "mismatch"  # stored bytes no longer match: integrity compromised
    UNAVAILABLE = "unavailable"  # stored original could not be read


class Evidence(Base):
    __tablename__ = "evidence_items"
    __table_args__ = (
        CheckConstraint(in_check("source_type", EvidenceSourceType), name="source_type"),
        CheckConstraint(in_check("processing_status", ProcessingStatus), name="processing_status"),
        CheckConstraint(in_check("integrity_status", IntegrityStatus), name="integrity_status"),
        UniqueConstraint(
            "investigation_id", "sequence_number", name="uq_evidence_items_investigation_sequence"
        ),
        Index("ix_evidence_items_investigation_id_uploaded_at", "investigation_id", "uploaded_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    sequence_number: Mapped[int] = mapped_column(Integer)
    # e.g. DF-2026-0001-E003; unique across the system.
    evidence_reference: Mapped[str] = mapped_column(String(32), unique=True)

    # --- Original file (immutable after intake) ---
    original_filename: Mapped[str] = mapped_column(String(255))
    file_extension: Mapped[str] = mapped_column(String(16))
    declared_media_type: Mapped[str | None] = mapped_column(String(127), default=None)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    # Storage key relative to the original-evidence root; derived only from UUIDs.
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)

    # --- Investigator-supplied intake metadata ---
    source_type: Mapped[EvidenceSourceType] = mapped_column(
        enum_column(EvidenceSourceType, "evidence_source_type")
    )
    description: Mapped[str] = mapped_column(Text, default="")
    provenance_notes: Mapped[str] = mapped_column(Text, default="")
    declared_utc_offset_minutes: Mapped[int | None] = mapped_column(Integer, default=None)
    clock_uncertainty_seconds: Mapped[float | None] = mapped_column(Float, default=None)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    # --- Integrity ---
    integrity_status: Mapped[IntegrityStatus] = mapped_column(
        enum_column(IntegrityStatus, "evidence_integrity_status")
    )
    last_verified_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    # --- Processing (derived; may be re-run) ---
    processing_status: Mapped[ProcessingStatus] = mapped_column(
        enum_column(ProcessingStatus, "evidence_processing_status"),
        default=ProcessingStatus.STORED,
    )
    parser_name: Mapped[str | None] = mapped_column(String(64), default=None)
    parser_version: Mapped[str | None] = mapped_column(String(32), default=None)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_record_count: Mapped[int] = mapped_column(Integer, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, default=0)
    parse_warnings: Mapped[list[str]] = mapped_column(JSONType, default=list)
    parse_error: Mapped[str | None] = mapped_column(Text, default=None)

    uploaded_by: Mapped[User] = relationship(foreign_keys=[uploaded_by_id], lazy="joined")


class EvidenceEvent(Base):
    """A normalized forensic event. Derived data: always traceable to its evidence item and
    source record, and replaceable by re-processing the immutable original."""

    __tablename__ = "evidence_events"
    __table_args__ = (
        Index(
            "ix_evidence_events_investigation_id_timestamp_utc", "investigation_id", "timestamp_utc"
        ),
        Index("ix_evidence_events_evidence_id_record_index", "evidence_id", "record_index"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investigations.id", ondelete="RESTRICT")
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence_items.id", ondelete="CASCADE")
    )
    record_index: Mapped[int] = mapped_column(Integer)
    source_record_ref: Mapped[str] = mapped_column(String(64))
    raw_record: Mapped[str] = mapped_column(Text)

    event_type: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    timestamp_original: Mapped[str | None] = mapped_column(String(128), default=None)
    timestamp_utc: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    ts_earliest: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    ts_latest: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    timezone_basis: Mapped[str] = mapped_column(String(32))
    timezone_assumption: Mapped[str | None] = mapped_column(Text, default=None)
    precision_seconds: Mapped[float | None] = mapped_column(Float, default=None)
    clock_uncertainty_seconds: Mapped[float | None] = mapped_column(Float, default=None)

    actor: Mapped[str | None] = mapped_column(String(255), default=None)
    device: Mapped[str | None] = mapped_column(String(255), default=None)
    source_ip: Mapped[str | None] = mapped_column(String(64), default=None)
    target: Mapped[str | None] = mapped_column(Text, default=None)
    session_id: Mapped[str | None] = mapped_column(String(255), default=None)
    correlation_id: Mapped[str | None] = mapped_column(String(255), default=None)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    warnings: Mapped[list[str]] = mapped_column(JSONType, default=list)

    parser_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    evidence: Mapped[Evidence] = relationship(lazy="joined")
