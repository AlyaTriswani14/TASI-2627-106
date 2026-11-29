"""reference_versions, districts, villages (data-model.md; research R13, KT-15)."""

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
from sqlalchemy.dialects.postgresql import UUID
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
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text)
    version_label: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    is_example: Mapped[bool] = mapped_column(Boolean)
    is_active: Mapped[bool] = mapped_column(Boolean)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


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
