"""businesses: data usaha tanpa identitas pribadi (data-model.md; FR-012–FR-014, FR-021, FR-034)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

OPERATIONAL_STATUSES = ("AKTIF", "BERHENTI", "PINDAH")
DATA_ORIGINS = ("ISIAN_FORMULIR", "DATA_AWAL_SINTETIS")


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (
        # Pasangan desa–kecamatan tidak cocok ditolak juga oleh basis data (FR-013).
        ForeignKeyConstraint(
            ["village_code", "district_code"],
            ["villages.code", "villages.district_code"],
            name="fk_businesses_village_district_villages",
        ),
        Index(
            "ix_businesses_village_code_business_name_norm", "village_code", "business_name_norm"
        ),
        CheckConstraint("years_operating >= 0", name="years_operating_nonnegative"),
        CheckConstraint("capital_idr >= 0", name="capital_idr_nonnegative"),
        CheckConstraint(r"nib ~ '^\d{13}$'", name="nib_format"),
        CheckConstraint("NOT (has_nib = false AND nib IS NOT NULL)", name="nib_consistent"),
        CheckConstraint("standardization_status = 'SIMULASI'", name="standardization_simulasi"),
        # created_by NULL hanya untuk data awal sintetis (aktor sistem, KT-27).
        CheckConstraint(
            "created_by IS NOT NULL OR data_origin = 'DATA_AWAL_SINTETIS'",
            name="created_by_or_seed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    district_code: Mapped[str] = mapped_column(Text)
    village_code: Mapped[str] = mapped_column(Text)
    business_name: Mapped[str | None] = mapped_column(String(150))
    business_name_norm: Mapped[str | None] = mapped_column(Text)
    business_type_raw: Mapped[str | None] = mapped_column(String(200))
    main_product_description: Mapped[str | None] = mapped_column(String(1000))
    years_operating: Mapped[int | None] = mapped_column(Integer)
    # Modal dalam rupiah penuh, bukan omzet; kosong berbeda dari 0 (FR-012).
    capital_idr: Mapped[int | None] = mapped_column(BigInteger)
    annual_sales_band: Mapped[str | None] = mapped_column(Text)
    has_nib: Mapped[bool | None] = mapped_column(Boolean)
    nib: Mapped[str | None] = mapped_column(String(13))
    has_pirt: Mapped[bool | None] = mapped_column(Boolean)
    has_halal: Mapped[bool | None] = mapped_column(Boolean)
    marketing_channels: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'"), default=list
    )
    training_history: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'"), default=list
    )
    operational_status: Mapped[str] = mapped_column(
        Enum(*OPERATIONAL_STATUSES, name="operational_status"), server_default="AKTIF"
    )
    data_origin: Mapped[str] = mapped_column(Enum(*DATA_ORIGINS, name="data_origin"))
    standardization_status: Mapped[str] = mapped_column(Text, server_default="SIMULASI")
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
