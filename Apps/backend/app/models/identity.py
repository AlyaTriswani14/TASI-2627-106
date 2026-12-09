"""business_identity: identitas pribadi terpisah, 1:1 dengan businesses (FR-021, research R14)."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class BusinessIdentity(Base):
    __tablename__ = "business_identity"
    __table_args__ = (
        CheckConstraint(r"nik ~ '^\d{16}$'", name="nik_format"),
        CheckConstraint(r"phone ~ '^\+?\d+$'", name="phone_format"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id"), primary_key=True
    )
    owner_name: Mapped[str | None] = mapped_column(String(150))
    owner_name_norm: Mapped[str | None] = mapped_column(Text)
    # identity_key(owner_name) untuk aturan duplikat impor (fitur 002, R10).
    owner_name_key: Mapped[str | None] = mapped_column(Text, index=True)
    # Tidak UNIQUE: NIK sama adalah sinyal duplikat, bukan larangan.
    nik: Mapped[str | None] = mapped_column(String(16), index=True)
    phone: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(500))
