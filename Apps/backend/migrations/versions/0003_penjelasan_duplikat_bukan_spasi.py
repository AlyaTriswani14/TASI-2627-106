"""Penjelasan duplikat wajib memuat minimal satu karakter bukan spasi (KT-41; T016).

CHECK lama `btrim(explanation) <> ''` menerima isian berisi tab atau baris baru saja,
karena btrim() tanpa argumen kedua hanya memangkas spasi.

Revision ID: 0003_penjelasan_duplikat
Revises: 0002_trigger_append_only
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_penjelasan_duplikat"
down_revision: str | None = "0002_trigger_append_only"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_duplicate_reviews_explanation_required"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), "duplicate_reviews", type_="check")
    op.create_check_constraint(op.f(NAME), "duplicate_reviews", r"explanation ~ '\S'")


def downgrade() -> None:
    op.drop_constraint(op.f(NAME), "duplicate_reviews", type_="check")
    op.create_check_constraint(op.f(NAME), "duplicate_reviews", "btrim(explanation) <> ''")
