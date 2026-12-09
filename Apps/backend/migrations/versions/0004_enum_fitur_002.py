"""Nilai enum baru fitur 002: asal data IMPOR dan lima tindakan audit (research R16; T009).

`ALTER TYPE ... ADD VALUE` dijalankan di `autocommit_block()` karena nilai enum baru tidak boleh
dipakai dalam transaksi yang sama dengan penambahannya; migrasi 0005 memakainya pada cek baru.

Downgrade sengaja tidak menghapus nilai enum: PostgreSQL tidak mendukung `ALTER TYPE ... DROP
VALUE`, dan membuat ulang tipe enum akan menulis ulang tabel `businesses` dan `audit_events`
(append-only). Nilai yang tertinggal tidak dipakai oleh skema 0003 dan tidak mengubah perilakunya.

Revision ID: 0004_enum_fitur_002
Revises: 0003_penjelasan_duplikat
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_enum_fitur_002"
down_revision: str | None = "0003_penjelasan_duplikat"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_AUDIT_ACTIONS = (
    "IMPORT_UPLOADED",
    "IMPORT_REIMPORT_CONTINUED",
    "IMPORT_COMMITTED",
    "IMPORT_CANCELLED",
    "DUPLICATE_PAIR_MARKED",
)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE data_origin ADD VALUE IF NOT EXISTS 'IMPOR'")
        for action in NEW_AUDIT_ACTIONS:
            op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{action}'")


def downgrade() -> None:
    # Nilai enum tidak dihapus (lihat docstring).
    pass
