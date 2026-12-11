"""reference_versions, districts, villages (data-model.md; research R13, KT-15).

Fitur 003 (data-model 003 §1, KT-127): kolom sumber, checksum, publikasi, jumlah per tingkat, dan
pencocokan PDF, wajib untuk `kind='KBLI'`. Trigger 0008 hanya mengizinkan perubahan `is_active` dan
kolom PDF (`BELUM_DICOCOKKAN → DICOCOKKAN`).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class ReferenceVersion(Base):
    __tablename__ = "reference_versions"
    __table_args__ = (
        # Satu versi aktif per jenis referensi.
        Index(
            "uq_reference_versions_active_kind",
            "kind",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        UniqueConstraint("kind", "source_sha256"),
        CheckConstraint(
            "kind <> 'KBLI' OR (source_filename IS NOT NULL AND source_sha256 IS NOT NULL "
            "AND publication IS NOT NULL AND entry_counts IS NOT NULL "
            "AND pdf_match_status IS NOT NULL)",
            name="kbli_fields_required",
        ),
        CheckConstraint("source_sha256 IS NULL OR source_sha256 ~ '^[0-9a-f]{64}$'",
                        name="source_sha256_format"),
        CheckConstraint(
            "pdf_match_status IS NULL OR pdf_match_status IN ('BELUM_DICOCOKKAN', 'DICOCOKKAN')",
            name="pdf_match_status_known",
        ),
        CheckConstraint(
            "(pdf_match_status = 'DICOCOKKAN') = "
            "(pdf_matched_at IS NOT NULL AND pdf_matched_by IS NOT NULL) "
            "OR pdf_match_status IS NULL",
            name="pdf_matched_fields",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text)
    version_label: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    is_example: Mapped[bool] = mapped_column(Boolean)
    is_active: Mapped[bool] = mapped_column(Boolean)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Fitur 003: wajib untuk `kind='KBLI'`, null untuk `WILAYAH`.
    source_filename: Mapped[str | None] = mapped_column(Text)
    source_sha256: Mapped[str | None] = mapped_column(Text)
    publication: Mapped[str | None] = mapped_column(Text)
    entry_counts: Mapped[dict | None] = mapped_column(JSONB)
    # Null = alat internal tanpa `--actor`. `use_alter` memutus siklus users → villages →
    # reference_versions → users saat metadata diurutkan (skema sendiri dari migrasi 0007).
    loaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", use_alter=True)
    )
    pdf_match_status: Mapped[str | None] = mapped_column(Text)
    pdf_matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pdf_matched_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", use_alter=True)
    )


class District(Base):
    __tablename__ = "districts"
    __table_args__ = (CheckConstraint(r"code ~ '^\d{2}\.\d{2}\.\d{2}$'", name="code_format"),)

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    reference_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference_versions.id"))


class Village(Base):
    __tablename__ = "villages"
    __table_args__ = (
        CheckConstraint(r"code ~ '^\d{2}\.\d{2}\.\d{2}\.\d{4}$'", name="code_format"),
        # Sasaran FK komposit dari businesses.
        UniqueConstraint("code", "district_code"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    district_code: Mapped[str] = mapped_column(ForeignKey("districts.code"))
    name: Mapped[str] = mapped_column(Text)
    reference_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference_versions.id"))
