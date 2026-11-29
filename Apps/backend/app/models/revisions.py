"""business_revisions: snapshot per revisi, append-only lewat trigger (research R16, KT-18)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class BusinessRevision(Base):
    __tablename__ = "business_revisions"
    __table_args__ = (
        UniqueConstraint("business_id", "revision"),
        # created_by NULL hanya pada revisi 1 data awal sintetis yang ditulis seed (KT-27).
        CheckConstraint(
            "created_by IS NOT NULL OR (revision = 1 AND "
            "business_snapshot->>'data_origin' = 'DATA_AWAL_SINTETIS')",
            name="created_by_or_seed",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"))
    revision: Mapped[int] = mapped_column(Integer)
    business_snapshot: Mapped[dict] = mapped_column(JSONB)
    # Tidak dibaca endpoint mana pun pada fitur 001.
    identity_snapshot: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
