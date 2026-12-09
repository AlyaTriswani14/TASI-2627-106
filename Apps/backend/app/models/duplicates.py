"""duplicate_reviews: keputusan "lanjut" atas kandidat duplikat dalam desa (FR-019, R15).

Fitur 002 (data-model 002 §7–§8, R11): sumber pasangan (`FORMULIR`/`IMPOR`), alasan kelanjutan
impor, dan status penandaan staf berversi. Riwayat penandaan disimpan append-only di
`duplicate_staff_markings`; penandaan tidak mengubah `businesses` atau `business_identity`.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

DUPLICATE_SOURCES = ("FORMULIR", "IMPOR")
MATCH_REASONS = ("NIK_SAMA", "NAMA_SAMA", "NAMA_JENIS_SAMA")
STAFF_STATUSES = ("BELUM_DITINJAU", "USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI")
# Pasangan alasan–status penandaan staf (data-model 002 §8).
MARKING_REASONS_BY_STATUS: dict[str, tuple[str, ...]] = {
    "USAHA_SAMA": ("NIK_DAN_USAHA_SAMA", "KONFIRMASI_LAPANGAN"),
    "USAHA_BERBEDA": ("PEMILIK_ATAU_JENIS_BERBEDA", "KONFIRMASI_LAPANGAN"),
    "BELUM_PASTI": ("INFORMASI_BELUM_CUKUP",),
}


def _marking_reason_check_sql() -> str:
    parts = []
    for status, reasons in MARKING_REASONS_BY_STATUS.items():
        listed = ", ".join(f"'{r}'" for r in reasons)
        parts.append(f"(status = '{status}' AND reason IN ({listed}))")
    return " OR ".join(parts)


class DuplicateReview(Base):
    __tablename__ = "duplicate_reviews"
    __table_args__ = (
        UniqueConstraint("business_id", "candidate_business_id"),
        CheckConstraint(
            "cardinality(match_reasons) > 0 AND "
            "match_reasons <@ ARRAY['NIK_SAMA', 'NAMA_SAMA', 'NAMA_JENIS_SAMA']::text[]",
            name="match_reasons_known",
        ),
        # Hanya keputusan "lanjut" yang dicatat (research R15 fitur 001).
        CheckConstraint("decision = 'LANJUT'", name="decision_lanjut"),
        # FORMULIR: penjelasan minimal satu karakter bukan spasi (KT-41); IMPOR: alasan kode.
        CheckConstraint(
            r"(source = 'FORMULIR' AND explanation IS NOT NULL AND explanation ~ '\S') OR "
            "(source = 'IMPOR' AND continue_reason IS NOT NULL AND import_row_id IS NOT NULL)",
            name="explanation_required",
        ),
        CheckConstraint("source IN ('FORMULIR', 'IMPOR')", name="source_known"),
        CheckConstraint(
            "continue_reason IS NULL OR "
            "continue_reason IN ('USAHA_BERBEDA_MENURUT_SUMBER', 'PERLU_PENINJAUAN_STAF')",
            name="continue_reason_known",
        ),
        CheckConstraint(
            "staff_status IN ('BELUM_DITINJAU', 'USAHA_SAMA', 'USAHA_BERBEDA', 'BELUM_PASTI') "
            "AND staff_status_version >= 0",
            name="staff_status_known",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"))
    candidate_business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"))
    match_reasons: Mapped[list[str]] = mapped_column(ARRAY(Text))
    decision: Mapped[str] = mapped_column(Text)
    # Berakses terbatas seperti record; tidak disalin ke audit (KT-28). NULL untuk sumber IMPOR.
    explanation: Mapped[str | None] = mapped_column(String(500))
    decided_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    business_revision: Mapped[int] = mapped_column(Integer)
    # --- Fitur 002 ---
    source: Mapped[str] = mapped_column(Text, server_default="FORMULIR", default="FORMULIR")
    import_row_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_rows.id"))
    continue_reason: Mapped[str | None] = mapped_column(Text)
    staff_status: Mapped[str] = mapped_column(
        Text, server_default="BELUM_DITINJAU", default="BELUM_DITINJAU"
    )
    staff_status_version: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    staff_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DuplicateStaffMarking(Base):
    __tablename__ = "duplicate_staff_markings"
    __table_args__ = (
        UniqueConstraint("duplicate_review_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(_marking_reason_check_sql(), name="reason_matches_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Nama FK eksplisit: nama bawaan konvensi melebihi 63 karakter PostgreSQL.
    duplicate_review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "duplicate_reviews.id", name="fk_duplicate_staff_markings_review_id_duplicate_reviews"
        )
    )
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
