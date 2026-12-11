"""rule_versions: aturan deterministik berversi (data-model 002 §1; FR-020, FR-026, R13).

Fitur 003 (data-model 003 §5, R18, KT-143): tiga jenis aturan dinas. Migrasi 0007 menyisipkan satu
versi aktif kosong `menunggu-dokumen-dinas` per jenis; isinya menunggu pedoman KBLI DKUKMPP.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

RULE_KINDS = (
    "SKALA_USAHA",
    "NORMALISASI_MODAL",
    "ATURAN_PENGODEAN_KBLI",
    "GLOSARIUM_P2A",
    "PADANAN_KLASTER",
)
_KIND_IN = ", ".join(f"'{kind}'" for kind in RULE_KINDS)


class RuleVersion(Base):
    __tablename__ = "rule_versions"
    __table_args__ = (
        UniqueConstraint("kind", "version_label"),
        CheckConstraint(f"kind IN ({_KIND_IN})", name="kind_known"),
        CheckConstraint("content_sha256 ~ '^[0-9a-f]{64}$'", name="sha256_format"),
        # Satu versi aktif per jenis.
        Index("uq_rule_versions_active_kind", "kind", unique=True,
              postgresql_where=text("is_active")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text)
    version_label: Mapped[str] = mapped_column(Text)
    source_reference: Mapped[str] = mapped_column(Text)
    content: Mapped[dict] = mapped_column(JSONB)
    content_sha256: Mapped[str] = mapped_column(Text)
    is_example: Mapped[bool] = mapped_column(Boolean)
    # Satu-satunya kolom yang boleh berubah (trigger 0006).
    is_active: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
