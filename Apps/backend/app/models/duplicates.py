"""duplicate_reviews: keputusan "lanjut" atas kandidat duplikat dalam desa (FR-019, R15)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class DuplicateReview(Base):
    __tablename__ = "duplicate_reviews"
    __table_args__ = (
        UniqueConstraint("business_id", "candidate_business_id"),
        CheckConstraint(
            "cardinality(match_reasons) > 0 AND "
            "match_reasons <@ ARRAY['NIK_SAMA', 'NAMA_SAMA']::text[]",
            name="match_reasons_known",
        ),
        # Hanya keputusan "lanjut" yang dicatat pada fitur 001 (research R15).
        CheckConstraint("decision = 'LANJUT'", name="decision_lanjut"),
        # Minimal satu karakter bukan spasi; btrim() tidak memangkas tab (migrasi 0003, KT-41).
        CheckConstraint(r"explanation ~ '\S'", name="explanation_required"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"))
    candidate_business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"))
    match_reasons: Mapped[list[str]] = mapped_column(ARRAY(Text))
    decision: Mapped[str] = mapped_column(Text)
    # Berakses terbatas seperti record; tidak disalin ke audit (KT-28).
    explanation: Mapped[str] = mapped_column(String(500))
    decided_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    business_revision: Mapped[int] = mapped_column(Integer)
