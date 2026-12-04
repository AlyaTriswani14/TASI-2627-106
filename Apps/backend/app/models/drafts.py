"""form_drafts: draf server milik satu operator (FR-030, research R17, KT-19)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class FormDraft(Base):
    __tablename__ = "form_drafts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    village_code: Mapped[str] = mapped_column(ForeignKey("villages.code"))
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("businesses.id"))
    base_revision: Mapped[int | None] = mapped_column(Integer)
    # Nilai mentah isian; identitas dipisah dari isian usaha.
    business_payload: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    identity_payload: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
