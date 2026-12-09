"""Phase C (Milestones 6-8): hypotheses, links, revisions, notes, reports; hash-chained,
append-only audit log.

Existing audit rows are chained in their original order (occurred_at, id) with the same
digest function the application uses, so verification covers history from before this
migration too.

Revision ID: 0004_phase_c
Revises: 0003_phase_b
Create Date: 2026-11-27
"""

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase_c"
down_revision: str | None = "0003_phase_b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
TS = sa.DateTime(timezone=True)
HYPOTHESIS_STATUS = (
    "open",
    "under_evaluation",
    "investigator_supported",
    "investigator_not_supported",
    "inconclusive",
)
ROLES = ("supporting", "contradicting", "limiting", "contextual")
TARGETS = ("evidence", "event", "finding")
NOTE_KINDS = ("observation", "question", "decision", "conclusion")


def _in(column: str, values: Sequence[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete="RESTRICT"
    )


def _digest(row: sa.Row, chain_index: int, prev_hash: str | None) -> str:
    """Frozen copy of app.services.audit.entry_digest (migrations must not import the app)."""
    details = row.details if isinstance(row.details, dict) else json.loads(row.details or "{}")
    canonical = json.dumps(
        {
            "chain_index": chain_index,
            "prev_hash": prev_hash,
            "occurred_at": row.occurred_at.astimezone(UTC).isoformat(),
            "actor_id": str(row.actor_id) if row.actor_id else None,
            "action": row.action,
            "investigation_id": str(row.investigation_id) if row.investigation_id else None,
            "details": details,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def upgrade() -> None:
    # --- Hypotheses -------------------------------------------------------------------------
    op.create_table(
        "hypotheses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("hypothesis_reference", sa.String(40), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("alternative_explanations", sa.Text(), nullable=False),
        sa.Column("assessment", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_by_id", sa.Uuid(), nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_hypotheses"),
        _fk("hypotheses", "investigation_id", "investigations"),
        _fk("hypotheses", "created_by_id", "users"),
        _fk("hypotheses", "updated_by_id", "users"),
        sa.UniqueConstraint("hypothesis_reference", name="uq_hypotheses_hypothesis_reference"),
        sa.UniqueConstraint("investigation_id", "sequence_number", name="uq_hypotheses_sequence"),
        sa.CheckConstraint(_in("status", HYPOTHESIS_STATUS), name="ck_hypotheses_status"),
    )
    op.create_index("ix_hypotheses_investigation_id", "hypotheses", ["investigation_id"])

    op.create_table(
        "hypothesis_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("hypothesis_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=False),
        sa.Column("target_key", sa.String(36), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=True),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("finding_id", sa.Uuid(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_hypothesis_links"),
        _fk("hypothesis_links", "investigation_id", "investigations"),
        _fk("hypothesis_links", "hypothesis_id", "hypotheses"),
        _fk("hypothesis_links", "evidence_id", "evidence_items"),
        _fk("hypothesis_links", "event_id", "evidence_events"),
        _fk("hypothesis_links", "finding_id", "findings"),
        _fk("hypothesis_links", "created_by_id", "users"),
        sa.UniqueConstraint(
            "hypothesis_id", "role", "target_type", "target_key", name="uq_hypothesis_links_target"
        ),
        sa.CheckConstraint(_in("role", ROLES), name="ck_hypothesis_links_role"),
        sa.CheckConstraint(_in("target_type", TARGETS), name="ck_hypothesis_links_target_type"),
        sa.CheckConstraint(
            "(CASE WHEN evidence_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN event_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN finding_id IS NULL THEN 0 ELSE 1 END) = 1",
            name="ck_hypothesis_links_exactly_one_target",
        ),
    )
    op.create_index("ix_hypothesis_links_hypothesis_id", "hypothesis_links", ["hypothesis_id"])

    op.create_table(
        "hypothesis_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("hypothesis_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot", JSON, nullable=False),
        sa.Column("changed_fields", JSON, nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("changed_by_id", sa.Uuid(), nullable=False),
        sa.Column("changed_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_hypothesis_revisions"),
        _fk("hypothesis_revisions", "investigation_id", "investigations"),
        _fk("hypothesis_revisions", "hypothesis_id", "hypotheses"),
        _fk("hypothesis_revisions", "changed_by_id", "users"),
    )
    op.create_index(
        "ix_hypothesis_revisions_hypothesis_id", "hypothesis_revisions", ["hypothesis_id"]
    )

    # --- Notes and reports ------------------------------------------------------------------
    op.create_table(
        "investigation_notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("hypothesis_id", sa.Uuid(), nullable=True),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_investigation_notes"),
        _fk("investigation_notes", "investigation_id", "investigations"),
        _fk("investigation_notes", "hypothesis_id", "hypotheses"),
        _fk("investigation_notes", "author_id", "users"),
        sa.CheckConstraint(_in("kind", NOTE_KINDS), name="ck_investigation_notes_kind"),
    )
    op.create_index(
        "ix_investigation_notes_investigation_id_created_at",
        "investigation_notes",
        ["investigation_id", "created_at"],
    )

    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("report_reference", sa.String(40), nullable=False),
        sa.Column("generator_version", sa.String(16), nullable=False),
        sa.Column("content_html", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("contents_summary", JSON, nullable=False),
        sa.Column("generated_by_id", sa.Uuid(), nullable=False),
        sa.Column("generated_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_reports"),
        _fk("reports", "investigation_id", "investigations"),
        _fk("reports", "generated_by_id", "users"),
        sa.UniqueConstraint("report_reference", name="uq_reports_report_reference"),
        sa.UniqueConstraint("investigation_id", "version", name="uq_reports_version"),
    )

    # --- Audit chain ------------------------------------------------------------------------
    op.add_column("audit_logs", sa.Column("chain_index", sa.Integer(), nullable=True))
    op.add_column("audit_logs", sa.Column("prev_hash", sa.String(64), nullable=True))
    op.add_column("audit_logs", sa.Column("entry_hash", sa.String(64), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT id, occurred_at, actor_id, action, investigation_id, details "
            "FROM audit_logs ORDER BY occurred_at, id"
        )
    ).all()
    prev: str | None = None
    for index, row in enumerate(rows, start=1):
        digest = _digest(row, index, prev)
        connection.execute(
            sa.text(
                "UPDATE audit_logs SET chain_index = :i, prev_hash = :p, entry_hash = :h "
                "WHERE id = :id"
            ),
            {"i": index, "p": prev, "h": digest, "id": row.id},
        )
        prev = digest

    with op.batch_alter_table("audit_logs") as batch:
        batch.alter_column("chain_index", nullable=False)
        batch.alter_column("entry_hash", nullable=False)
        batch.create_unique_constraint("uq_audit_logs_chain_index", ["chain_index"])

    if connection.dialect.name == "postgresql":
        op.execute(
            """
            CREATE FUNCTION audit_logs_append_only() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit_logs is append-only (% refused)', TG_OP;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            "CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs "
            "FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only();"
        )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs;")
        op.execute("DROP FUNCTION IF EXISTS audit_logs_append_only();")
    with op.batch_alter_table("audit_logs") as batch:
        batch.drop_constraint("uq_audit_logs_chain_index", type_="unique")
        batch.drop_column("entry_hash")
        batch.drop_column("prev_hash")
        batch.drop_column("chain_index")
    op.drop_table("reports")
    op.drop_table("investigation_notes")
    op.drop_table("hypothesis_revisions")
    op.drop_table("hypothesis_links")
    op.drop_table("hypotheses")
