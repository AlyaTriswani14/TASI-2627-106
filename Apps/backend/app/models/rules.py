"""rule_versions: aturan deterministik berversi (data-model 002 §1; FR-020, FR-026, R13)."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

RULE_KINDS = ("SKALA_USAHA", "NORMALISASI_MODAL")


class RuleVersion(Base):
    __tablename__ = "rule_versions"
    __table_args__ = (
        UniqueConstraint("kind", "version_label"),
        CheckConstraint("kind IN ('SKALA_USAHA', 'NORMALISASI_MODAL')", name="kind_known"),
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
