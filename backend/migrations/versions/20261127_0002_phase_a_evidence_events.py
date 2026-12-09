"""Phase A (Milestones 2-3): evidence items and normalized events.

Revision ID: 0002_phase_a
Revises: 0001_m1
Create Date: 2026-11-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase_a"
down_revision: str | None = "0001_m1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCE_TYPES = (
    "cloud_audit",
    "authentication_log",
    "endpoint_log",
    "browser_history",
    "network_log",
    "email",
    "application_log",
    "other",
)
PROCESSING = ("stored", "processed", "processed_with_warnings", "failed")
INTEGRITY = ("verified", "mismatch", "unavailable")
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _in(column: str, values: Sequence[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table(
        "evidence_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("evidence_reference", sa.String(32), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("file_extension", sa.String(16), nullable=False),
        sa.Column("declared_media_type", sa.String(127), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_key", sa.String(200), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("provenance_notes", sa.Text(), nullable=False),
        sa.Column("declared_utc_offset_minutes", sa.Integer(), nullable=True),
        sa.Column("clock_uncertainty_seconds", sa.Float(), nullable=True),
        sa.Column("uploaded_by_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("integrity_status", sa.String(32), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processing_status", sa.String(32), nullable=False),
        sa.Column("parser_name", sa.String(64), nullable=True),
        sa.Column("parser_version", sa.String(32), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_count", sa.Integer(), nullable=False),
        sa.Column("rejected_record_count", sa.Integer(), nullable=False),
        sa.Column("warning_count", sa.Integer(), nullable=False),
        sa.Column("parse_warnings", JSON, nullable=False),
        sa.Column("parse_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_items"),
        sa.ForeignKeyConstraint(
            ["investigation_id"],
            ["investigations.id"],
            name="fk_evidence_items_investigation_id_investigations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_id"],
            ["users.id"],
            name="fk_evidence_items_uploaded_by_id_users",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("evidence_reference", name="uq_evidence_items_evidence_reference"),
        sa.UniqueConstraint("storage_key", name="uq_evidence_items_storage_key"),
        sa.UniqueConstraint(
            "investigation_id", "sequence_number", name="uq_evidence_items_investigation_sequence"
        ),
        sa.CheckConstraint(_in("source_type", SOURCE_TYPES), name="ck_evidence_items_source_type"),
        sa.CheckConstraint(
            _in("processing_status", PROCESSING), name="ck_evidence_items_processing_status"
        ),
        sa.CheckConstraint(
            _in("integrity_status", INTEGRITY), name="ck_evidence_items_integrity_status"
        ),
    )
    op.create_index(
        "ix_evidence_items_investigation_id_uploaded_at",
        "evidence_items",
        ["investigation_id", "uploaded_at"],
    )

    op.create_table(
        "evidence_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("record_index", sa.Integer(), nullable=False),
        sa.Column("source_record_ref", sa.String(64), nullable=False),
        sa.Column("raw_record", sa.Text(), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=True),
        sa.Column("timestamp_original", sa.String(128), nullable=True),
        sa.Column("timestamp_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ts_earliest", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ts_latest", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timezone_basis", sa.String(32), nullable=False),
        sa.Column("timezone_assumption", sa.Text(), nullable=True),
        sa.Column("precision_seconds", sa.Float(), nullable=True),
        sa.Column("clock_uncertainty_seconds", sa.Float(), nullable=True),
        sa.Column("actor", sa.String(255), nullable=True),
        sa.Column("device", sa.String(255), nullable=True),
        sa.Column("source_ip", sa.String(64), nullable=True),
        sa.Column("target", sa.Text(), nullable=True),
        sa.Column("session_id", sa.String(255), nullable=True),
        sa.Column("correlation_id", sa.String(255), nullable=True),
        sa.Column("attributes", JSON, nullable=False),
        sa.Column("warnings", JSON, nullable=False),
        sa.Column("parser_version", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_events"),
        sa.ForeignKeyConstraint(
            ["investigation_id"],
            ["investigations.id"],
            name="fk_evidence_events_investigation_id_investigations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence_items.id"],
            name="fk_evidence_events_evidence_id_evidence_items",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_evidence_events_event_type", "evidence_events", ["event_type"])
    op.create_index(
        "ix_evidence_events_investigation_id_timestamp_utc",
        "evidence_events",
        ["investigation_id", "timestamp_utc"],
    )
    op.create_index(
        "ix_evidence_events_evidence_id_record_index",
        "evidence_events",
        ["evidence_id", "record_index"],
    )


def downgrade() -> None:
    op.drop_table("evidence_events")
    op.drop_table("evidence_items")
