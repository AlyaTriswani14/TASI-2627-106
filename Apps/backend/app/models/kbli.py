"""kbli_entries, kbli_pdf_checks, kbli_pdf_check_items (data-model 003 §2–§3; R2, R4, KT-127).

Ketiga tabel append-only (trigger 0008). Halaman disimpan sebagai teks digit (KT-147 pilihan (a)).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

KBLI_LEVELS = ("KATEGORI", "GOLONGAN_POKOK", "GOLONGAN", "SUBGOLONGAN", "KELOMPOK")
# Format kode per tingkat; sama dengan CHECK `ck_kbli_entries_code_format` (migrasi 0007).
KBLI_CODE_PATTERNS = {
    "KATEGORI": r"^[A-V]$",
    "GOLONGAN_POKOK": r"^[0-9]{2}$",
    "GOLONGAN": r"^[0-9]{3}$",
    "SUBGOLONGAN": r"^[0-9]{4}$",
    "KELOMPOK": r"^[0-9]{5}$",
}
PDF_MATCH_STATUSES = ("BELUM_DICOCOKKAN", "DICOCOKKAN")


class KbliEntry(Base):
    __tablename__ = "kbli_entries"
    __table_args__ = (
        UniqueConstraint("version_id", "code"),
        ForeignKeyConstraint(
            ["version_id", "parent_code"], ["kbli_entries.version_id", "kbli_entries.code"],
            name="fk_kbli_entries_parent", deferrable=True, initially="DEFERRED",
        ),
        Index("ix_kbli_entries_version_level_code", "version_id", "level", "code"),
        CheckConstraint(
            "level IN ('KATEGORI', 'GOLONGAN_POKOK', 'GOLONGAN', 'SUBGOLONGAN', 'KELOMPOK')",
            name="level_known",
        ),
        CheckConstraint("(level = 'KATEGORI') = (parent_code IS NULL)", name="parent_required"),
        CheckConstraint("book_page ~ '^[0-9]+$' AND pdf_page ~ '^[0-9]+$'", name="page_digits"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference_versions.id"))
    level: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    # Uraian resmi apa adanya, termasuk catatan cakupan/pengecualian.
    description: Mapped[str] = mapped_column(Text)
    parent_code: Mapped[str | None] = mapped_column(Text)
    category_code: Mapped[str] = mapped_column(Text)
    book_page: Mapped[str] = mapped_column(Text)
    pdf_page: Mapped[str] = mapped_column(Text)
    source_sheet: Mapped[str] = mapped_column(Text)
    source_row: Mapped[int] = mapped_column(Integer)


class KbliPdfCheck(Base):
    """Pencocokan sampel kamus terhadap PDF oleh staf dinas (FR-005)."""

    __tablename__ = "kbli_pdf_checks"
    __table_args__ = (
        CheckConstraint("result IN ('SESUAI', 'TIDAK_SESUAI')", name="result_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference_versions.id"))
    sample_seed: Mapped[int] = mapped_column(Integer)
    checker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    result: Mapped[str] = mapped_column(Text)
    # Jumlah per tingkat; wajib >= 5/5/5/5/10 dan total >= 30 (CHECK migrasi 0007).
    item_counts: Mapped[dict] = mapped_column(JSONB)


class KbliPdfCheckItem(Base):
    __tablename__ = "kbli_pdf_check_items"

    check_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("kbli_pdf_checks.id"), primary_key=True
    )
    entry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("kbli_entries.id"), primary_key=True)
    title_ok: Mapped[bool] = mapped_column(Boolean)
    description_ok: Mapped[bool] = mapped_column(Boolean)
    scope_notes_ok: Mapped[bool] = mapped_column(Boolean)
    # Tanpa data pribadi.
    note: Mapped[str | None] = mapped_column(Text)
