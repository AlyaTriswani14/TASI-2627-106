"""audit_events: kejadian audit append-only (data-model.md kebijakan audit; KT-27, KT-28)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

AUDIT_ACTIONS = ("BUSINESS_CREATED", "BUSINESS_UPDATED", "STATUS_CHANGED", "DUPLICATE_CONTINUED")
ACTOR_KINDS = ("PENGGUNA", "SISTEM_DATA_AWAL")

# Daftar tertutup kode alasan per tindakan (data-model.md; KT-28, constitution v2.1.0).
REASONS_BY_ACTION: dict[str, tuple[str, ...]] = {
    "BUSINESS_CREATED": ("PENDATAAN_BARU", "DATA_AWAL_SINTETIS"),
    "BUSINESS_UPDATED": ("KOREKSI_ISIAN", "PEMUTAKHIRAN_USAHA"),
    "STATUS_CHANGED": ("KOREKSI_STATUS", "PERUBAHAN_KEADAAN_USAHA"),
    "DUPLICATE_CONTINUED": ("DUPLIKAT_DITINJAU",),
}
# Hanya BUSINESS_UPDATED yang boleh tanpa alasan.
REASON_OPTIONAL_ACTIONS = ("BUSINESS_UPDATED",)
# Label Bahasa Indonesia ditetapkan aplikasi dari kode, tidak dari teks pengguna (data-model.md).
REASON_LABELS: dict[str, str] = {
    "PENDATAAN_BARU": "Pendataan baru",
    "DATA_AWAL_SINTETIS": "Data awal sintetis",
    "KOREKSI_ISIAN": "Koreksi isian",
    "PEMUTAKHIRAN_USAHA": "Pemutakhiran data usaha",
    "KOREKSI_STATUS": "Koreksi status",
    "PERUBAHAN_KEADAAN_USAHA": "Perubahan keadaan usaha",
    "DUPLIKAT_DITINJAU": "Kemungkinan duplikat ditinjau",
}


def _reason_check_sql() -> str:
    parts = []
    for action, codes in REASONS_BY_ACTION.items():
        listed = ", ".join(f"'{code}'" for code in codes)
        allowed = f"(reason IS NOT NULL AND reason IN ({listed}))"
        if action in REASON_OPTIONAL_ACTIONS:
            allowed = f"(reason IS NULL OR {allowed})"
        parts.append(f"(action = '{action}' AND {allowed})")
    return " OR ".join(parts)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "(actor_kind = 'PENGGUNA' AND actor_user_id IS NOT NULL) OR "
            "(actor_kind = 'SISTEM_DATA_AWAL' AND actor_user_id IS NULL)",
            name="actor_consistent",
        ),
        CheckConstraint(
            "actor_kind <> 'SISTEM_DATA_AWAL' OR action = 'BUSINESS_CREATED'",
            name="system_actor_only_created",
        ),
        CheckConstraint(_reason_check_sql(), name="reason_matches_action"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"))
    action: Mapped[str] = mapped_column(Enum(*AUDIT_ACTIONS, name="audit_action"))
    actor_kind: Mapped[str] = mapped_column(Enum(*ACTOR_KINDS, name="audit_actor_kind"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    revision_before: Mapped[int | None] = mapped_column(Integer)
    revision_after: Mapped[int] = mapped_column(Integer)
    changes: Mapped[list] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
