"""Past days and undo (ADR-035): keep each load's files for a year; let Dana undo the last load.

- load_inputs (logging layer): the seven files a load used (after the sales merge), compressed (about
  0.36 MB a load). A past day is rebuilt from the load that was current on it, so "view as of" keeps
  working after newer uploads. Pruned after business_rules.history_keep_days (365).
- load_runs.restored_from_run_id / undone_at / undone_by, and status "undone": an undo loads an earlier
  load's files again and marks the load it rolled back. uploads.status gains "undone" too.

Additive only (a new table, nullable columns, a wider CHECK), so it runs safely BEFORE the code that
uses it is deployed: the old code never writes the new values.

Revision ID: 0008
Revises: 0007
Created: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Every table this migration creates (tests/unit/test_invariants.py checks RLS covers them all).
ALL_TABLES = ("load_inputs",)

LOAD_STATUSES_OLD = "status IN ('running', 'succeeded', 'failed')"
LOAD_STATUSES_NEW = "status IN ('running', 'succeeded', 'failed', 'undone')"
UPLOAD_STATUSES_OLD = "status IN ('open', 'checked', 'loaded', 'failed', 'discarded')"
UPLOAD_STATUSES_NEW = "status IN ('open', 'checked', 'loaded', 'failed', 'discarded', 'undone')"


def upgrade() -> None:
    op.create_table(
        "load_inputs",
        sa.Column("load_run_id", sa.BigInteger(), nullable=False),
        sa.Column("slot", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["load_run_id"],
            ["load_runs.id"],
            name=op.f("fk_load_inputs_load_run_id_load_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("load_run_id", "slot", name=op.f("pk_load_inputs")),
    )
    op.add_column("load_runs", sa.Column("restored_from_run_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_load_runs_restored_from_run_id_load_runs"),
        "load_runs",
        "load_runs",
        ["restored_from_run_id"],
        ["id"],
    )
    op.add_column("load_runs", sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("load_runs", sa.Column("undone_by", sa.Text(), nullable=True))
    op.drop_constraint(op.f("ck_load_runs_status"), "load_runs", type_="check")
    op.create_check_constraint(op.f("ck_load_runs_status"), "load_runs", LOAD_STATUSES_NEW)
    op.drop_constraint(op.f("ck_uploads_status"), "uploads", type_="check")
    op.create_check_constraint(op.f("ck_uploads_status"), "uploads", UPLOAD_STATUSES_NEW)
    # --- Row Level Security on every new table (ADR-015) ---------------------------------
    for table in ALL_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.execute("UPDATE uploads SET status = 'loaded' WHERE status = 'undone'")
    op.drop_constraint(op.f("ck_uploads_status"), "uploads", type_="check")
    op.create_check_constraint(op.f("ck_uploads_status"), "uploads", UPLOAD_STATUSES_OLD)
    op.execute("UPDATE load_runs SET status = 'failed' WHERE status = 'undone'")
    op.drop_constraint(op.f("ck_load_runs_status"), "load_runs", type_="check")
    op.create_check_constraint(op.f("ck_load_runs_status"), "load_runs", LOAD_STATUSES_OLD)
    op.drop_column("load_runs", "undone_by")
    op.drop_column("load_runs", "undone_at")
    op.drop_constraint(op.f("fk_load_runs_restored_from_run_id_load_runs"), "load_runs", type_="foreignkey")
    op.drop_column("load_runs", "restored_from_run_id")
    op.drop_table("load_inputs")
