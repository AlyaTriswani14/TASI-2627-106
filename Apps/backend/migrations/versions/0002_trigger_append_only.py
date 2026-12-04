"""Trigger append-only untuk business_revisions dan audit_events (research R16, KT-18; FR-029).

Revision ID: 0002_trigger_append_only
Revises: 0001_skema_fitur_001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_trigger_append_only"
down_revision: str | None = "0001_skema_fitur_001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("business_revisions", "audit_events")


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION reject_append_only_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Tabel % bersifat append-only: % tidak diizinkan.',
                TG_TABLE_NAME, TG_OP;
        END;
        $$;
        """
    )
    for table in TABLES:
        op.execute(
            f"""
            CREATE TRIGGER {table}_append_only
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION reject_append_only_change();
            """
        )


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
    op.execute("DROP FUNCTION IF EXISTS reject_append_only_change()")
