"""Batch impor, berkas sumber, dan baris pratinjau (data-model 002 §2–§4; FR-001–FR-016).

Berkas asli (`import_source_files`) dan nilai sel per baris (`import_rows.source_cells`) tidak dapat
diubah; batch terkonfirmasi beserta baris dan berkasnya tidak dapat diubah atau dihapus (trigger
migrasi 0006, Prinsip V).
"""

import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

# Satu sumber untuk status dan kode (KT-36).
BATCH_STATUSES = ("UNGGAHAN", "PRATINJAU", "DIKONFIRMASI", "DIBATALKAN")
BatchStatus = Literal["UNGGAHAN", "PRATINJAU", "DIKONFIRMASI", "DIBATALKAN"]
ROW_STATUSES = ("VALID", "VALID_DENGAN_TEMUAN", "BERMASALAH", "DIKECUALIKAN")
RowStatus = Literal["VALID", "VALID_DENGAN_TEMUAN", "BERMASALAH", "DIKECUALIKAN"]
REIMPORT_REASONS = ("IMPOR_SEBELUMNYA_KELIRU", "DIMINTA_DINAS")
DUPLICATE_DECISIONS = ("IMPOR_TERPISAH", "KECUALIKAN")
DUPLICATE_CONTINUE_REASONS = ("USAHA_BERBEDA_MENURUT_SUMBER", "PERLU_PENINJAUAN_STAF")
# Aksi koreksi baris pratinjau (contracts §3.1). Dua aksi duplikat dipakai mulai US3.
ROW_ACTIONS = (
    "PILIH_DESA",
    "ISI_MODAL",
    "MODAL_KOSONG",
    "KECUALIKAN",
    "BATAL_KECUALIKAN",
    "DUPLIKAT_IMPOR_TERPISAH",
    "DUPLIKAT_KECUALIKAN",
)
MAX_FILE_BYTES = 10 * 1024 * 1024


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(_in("status", BATCH_STATUSES), name="status_known"),
        CheckConstraint("file_size > 0 AND file_size <= 10485760", name="file_size_limit"),
        CheckConstraint(
            "status IN ('UNGGAHAN', 'DIBATALKAN') OR sheet_name IS NOT NULL",
            name="sheet_required",
        ),
        CheckConstraint("header_row >= 1", name="header_row_positive"),
        CheckConstraint(
            "(previous_batch_id IS NULL AND reimport_reason IS NULL) OR "
            "(previous_batch_id IS NOT NULL AND reimport_reason IS NOT NULL AND "
            "reimport_reason IN ('IMPOR_SEBELUMNYA_KELIRU', 'DIMINTA_DINAS'))",
            name="reimport_consistent",
        ),
        CheckConstraint(
            "(status = 'DIKONFIRMASI') = (committed_by IS NOT NULL AND committed_at IS NOT NULL "
            "AND created_count IS NOT NULL) AND (committed_by IS NULL) = (committed_at IS NULL)",
            name="committed_consistent",
        ),
        CheckConstraint(
            "(status = 'DIBATALKAN') = (cancelled_by IS NOT NULL AND cancelled_at IS NOT NULL) "
            "AND (cancelled_by IS NULL) = (cancelled_at IS NULL)",
            name="cancelled_consistent",
        ),
        Index("ix_import_batches_reimport", "file_sha256", "sheet_name",
              postgresql_where=text("status = 'DIKONFIRMASI'")),
        Index("ix_import_batches_uploaded_at", "uploaded_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status: Mapped[str] = mapped_column(Text)
    # Tidak pernah dicatat di log atau audit; dikosongkan saat dibatalkan.
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(CHAR(64))
    file_size: Mapped[int] = mapped_column(Integer)
    sheets: Mapped[list] = mapped_column(JSONB)
    sheet_name: Mapped[str | None] = mapped_column(Text)
    header_row: Mapped[int | None] = mapped_column(Integer)
    header_columns: Mapped[list | None] = mapped_column(JSONB)
    mapping: Mapped[dict | None] = mapped_column(JSONB)
    synonyms_version: Mapped[str | None] = mapped_column(Text)
    capital_rule_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("rule_versions.id")
    )
    previous_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    reimport_reason: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"), default=dict)
    created_count: Mapped[int | None] = mapped_column(Integer)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    preview_built_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    committed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportSourceFile(Base):
    __tablename__ = "import_source_files"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_batches.id"), primary_key=True
    )
    content: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(CHAR(64))
    size: Mapped[int] = mapped_column(Integer)


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (
        UniqueConstraint("batch_id", "row_number"),
        UniqueConstraint("business_id"),
        CheckConstraint("row_number >= 1", name="row_number_positive"),
        CheckConstraint(_in("status", ROW_STATUSES), name="status_known"),
        CheckConstraint(
            "(duplicate_decision IS NULL AND duplicate_reason IS NULL) OR "
            "(duplicate_decision = 'KECUALIKAN' AND duplicate_reason IS NULL) OR "
            "(duplicate_decision = 'IMPOR_TERPISAH' AND duplicate_reason IS NOT NULL AND "
            "duplicate_reason IN "
            "('USAHA_BERBEDA_MENURUT_SUMBER', 'PERLU_PENINJAUAN_STAF'))",
            name="duplicate_decision_consistent",
        ),
        CheckConstraint(
            "(status = 'DIKECUALIKAN') = (excluded_by IS NOT NULL) "
            "AND (excluded_by IS NULL) = (excluded_at IS NULL)",
            name="excluded_consistent",
        ),
        Index("ix_import_rows_batch_id_status", "batch_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id"))
    row_number: Mapped[int] = mapped_column(Integer)
    source_no: Mapped[str | None] = mapped_column(Text)
    # Seluruh kolom baris termasuk yang tak terpetakan: {"A": {"t": "s", "v": "…"}} (R2).
    source_cells: Mapped[dict] = mapped_column(JSONB)
    mapped_values: Mapped[dict] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    village_code: Mapped[str | None] = mapped_column(Text)
    district_code: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    findings: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"), default=list)
    corrections: Mapped[list] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list
    )
    duplicate_matches: Mapped[list] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list
    )
    duplicate_decision: Mapped[str | None] = mapped_column(Text)
    duplicate_reason: Mapped[str | None] = mapped_column(Text)
    duplicate_decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    duplicate_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    excluded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    excluded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("businesses.id"))
