"""Phase B (Milestones 4-5): analysis runs, findings and reviews, evidence dependency links,
reliability assessments.

Revision ID: 0003_phase_b
Revises: 0002_phase_a
Create Date: 2026-11-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase_b"
down_revision: str | None = "0002_phase_a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
TS = sa.DateTime(timezone=True)

FINDING_STATUS = (
    "unresolved",
    "under_investigation",
    "explained",
    "confirmed_conflict",
    "dismissed",
    "insufficient_evidence",
)
FINDING_TYPE = (
    "temporal_ordering_conflict",
    "temporal_ordering_indeterminate",
    "attribute_conflict",
    "evidence_dependency",
    "unsupported_claim",
)
PRIORITY = ("high", "medium", "low")
RELATIONSHIP = ("duplicate_of", "derived_from", "shared_source", "dependent_on")
DIMENSIONS = {
    "provenance": ("documented", "partial", "unknown"),
    "integrity": ("verified", "not_verified", "unknown"),
    "completeness": ("complete", "partial", "unknown"),
    "timestamp_quality": ("known", "uncertain", "unknown"),
    "context": ("sufficient", "limited", "unknown"),
    "corroboration": ("independent", "possibly_dependent", "none", "unknown"),
}


def _in(column: str, values: Sequence[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(
    table: str, column: str, target: str, ondelete: str = "RESTRICT"
) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete=ondelete
    )


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("started_by_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", TS, nullable=False),
        sa.Column("completed_at", TS, nullable=False),
        sa.Column("rule_versions", JSON, nullable=False),
        sa.Column("event_count", sa.Integer(), nullable=False),
        sa.Column("summary", JSON, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_analysis_runs"),
        _fk("analysis_runs", "investigation_id", "investigations"),
        _fk("analysis_runs", "started_by_id", "users"),
        sa.UniqueConstraint(
            "investigation_id", "sequence_number", name="uq_analysis_runs_sequence"
        ),
    )

    op.create_table(
        "findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("finding_reference", sa.String(40), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("rule_id", sa.String(16), nullable=False),
        sa.Column("rule_version", sa.String(16), nullable=False),
        sa.Column("definition_id", sa.String(64), nullable=False),
        sa.Column("finding_type", sa.String(32), nullable=False),
        sa.Column("priority", sa.String(32), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("observed", JSON, nullable=False),
        sa.Column("event_ids", JSON, nullable=False),
        sa.Column("evidence_ids", JSON, nullable=False),
        sa.Column("hypothesis_id", sa.Uuid(), nullable=True),
        sa.Column("limitations", JSON, nullable=False),
        sa.Column("uncertainty", sa.Text(), nullable=False),
        sa.Column("possible_explanations", JSON, nullable=False),
        sa.Column("still_detected", sa.Boolean(), nullable=False),
        sa.Column("first_detected_run_id", sa.Uuid(), nullable=False),
        sa.Column("last_detected_run_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("reviewed_by_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", TS, nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_findings"),
        _fk("findings", "investigation_id", "investigations"),
        _fk("findings", "first_detected_run_id", "analysis_runs"),
        _fk("findings", "last_detected_run_id", "analysis_runs"),
        _fk("findings", "reviewed_by_id", "users"),
        sa.UniqueConstraint("finding_reference", name="uq_findings_finding_reference"),
        sa.UniqueConstraint("investigation_id", "fingerprint", name="uq_findings_fingerprint"),
        sa.UniqueConstraint("investigation_id", "sequence_number", name="uq_findings_sequence"),
        sa.CheckConstraint(_in("status", FINDING_STATUS), name="ck_findings_status"),
        sa.CheckConstraint(_in("finding_type", FINDING_TYPE), name="ck_findings_finding_type"),
        sa.CheckConstraint(_in("priority", PRIORITY), name="ck_findings_priority"),
    )
    op.create_index(
        "ix_findings_investigation_id_status", "findings", ["investigation_id", "status"]
    )

    op.create_table(
        "finding_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("finding_id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_finding_reviews"),
        _fk("finding_reviews", "finding_id", "findings"),
        _fk("finding_reviews", "investigation_id", "investigations"),
        _fk("finding_reviews", "reviewer_id", "users"),
    )
    op.create_index("ix_finding_reviews_finding_id", "finding_reviews", ["finding_id"])

    op.create_table(
        "evidence_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("source_evidence_id", sa.Uuid(), nullable=False),
        sa.Column("related_evidence_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", sa.String(32), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_relationships"),
        _fk("evidence_relationships", "investigation_id", "investigations"),
        _fk("evidence_relationships", "source_evidence_id", "evidence_items"),
        _fk("evidence_relationships", "related_evidence_id", "evidence_items"),
        _fk("evidence_relationships", "created_by_id", "users"),
        sa.UniqueConstraint(
            "source_evidence_id",
            "related_evidence_id",
            "relationship_type",
            name="uq_evidence_relationships_pair_type",
        ),
        sa.CheckConstraint(
            _in("relationship_type", RELATIONSHIP),
            name="ck_evidence_relationships_relationship_type",
        ),
        sa.CheckConstraint(
            "source_evidence_id <> related_evidence_id", name="ck_evidence_relationships_not_self"
        ),
    )
    op.create_index(
        "ix_evidence_relationships_investigation_id", "evidence_relationships", ["investigation_id"]
    )

    op.create_table(
        "reliability_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        *(sa.Column(name, sa.String(32), nullable=False) for name in DIMENSIONS),
        sa.Column("reasons", JSON, nullable=False),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("assessed_by_id", sa.Uuid(), nullable=False),
        sa.Column("assessed_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_reliability_assessments"),
        _fk("reliability_assessments", "investigation_id", "investigations"),
        _fk("reliability_assessments", "evidence_id", "evidence_items"),
        _fk("reliability_assessments", "assessed_by_id", "users"),
        *(
            sa.CheckConstraint(_in(name, values), name=f"ck_reliability_assessments_{name}")
            for name, values in DIMENSIONS.items()
        ),
    )
    op.create_index(
        "ix_reliability_assessments_evidence_id_assessed_at",
        "reliability_assessments",
        ["evidence_id", "assessed_at"],
    )


def downgrade() -> None:
    op.drop_table("reliability_assessments")
    op.drop_table("evidence_relationships")
    op.drop_table("finding_reviews")
    op.drop_table("findings")
    op.drop_table("analysis_runs")
