"""audit_events: kejadian audit append-only (data-model.md kebijakan audit; KT-27, KT-28).

Fitur 002 (data-model 002 §9, R17): tindakan impor dan penandaan pasangan duplikat. Setiap kejadian
punya tepat satu sasaran sesuai tindakannya: usaha (`business_id`), batch impor
(`import_batch_id`), atau pasangan duplikat (`duplicate_review_id`).
"""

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

BUSINESS_ACTIONS = ("BUSINESS_CREATED", "BUSINESS_UPDATED", "STATUS_CHANGED", "DUPLICATE_CONTINUED")
IMPORT_ACTIONS = (
    "IMPORT_UPLOADED",
    "IMPORT_REIMPORT_CONTINUED",
    "IMPORT_COMMITTED",
    "IMPORT_CANCELLED",
)
PAIR_ACTIONS = ("DUPLICATE_PAIR_MARKED",)
AUDIT_ACTIONS = BUSINESS_ACTIONS + IMPORT_ACTIONS + PAIR_ACTIONS
ACTOR_KINDS = ("PENGGUNA", "SISTEM_DATA_AWAL")

# Daftar tertutup kode alasan per tindakan (data-model.md; KT-28, constitution v2.1.0; 002 §9).
# Tuple kosong = alasan wajib NULL (alasan asal tindakan tidak diperlukan).
REASONS_BY_ACTION: dict[str, tuple[str, ...]] = {
    "BUSINESS_CREATED": ("PENDATAAN_BARU", "DATA_AWAL_SINTETIS", "IMPOR_DATA"),
    "BUSINESS_UPDATED": ("KOREKSI_ISIAN", "PEMUTAKHIRAN_USAHA"),
    "STATUS_CHANGED": ("KOREKSI_STATUS", "PERUBAHAN_KEADAAN_USAHA"),
    "DUPLICATE_CONTINUED": (
        "DUPLIKAT_DITINJAU",
        "USAHA_BERBEDA_MENURUT_SUMBER",
        "PERLU_PENINJAUAN_STAF",
    ),
    "IMPORT_UPLOADED": (),
    "IMPORT_REIMPORT_CONTINUED": ("IMPOR_SEBELUMNYA_KELIRU", "DIMINTA_DINAS"),
    "IMPORT_COMMITTED": (),
    "IMPORT_CANCELLED": (),
    "DUPLICATE_PAIR_MARKED": (
        "NIK_DAN_USAHA_SAMA",
        "KONFIRMASI_LAPANGAN",
        "PEMILIK_ATAU_JENIS_BERBEDA",
        "INFORMASI_BELUM_CUKUP",
    ),
}
# Hanya BUSINESS_UPDATED yang boleh dengan atau tanpa alasan.
REASON_OPTIONAL_ACTIONS = ("BUSINESS_UPDATED",)
# Label Bahasa Indonesia ditetapkan aplikasi dari kode, tidak dari teks pengguna (data-model.md).
REASON_LABELS: dict[str, str] = {
    "PENDATAAN_BARU": "Pendataan baru",
    "DATA_AWAL_SINTETIS": "Data awal sintetis",
    "IMPOR_DATA": "Impor data",
    "KOREKSI_ISIAN": "Koreksi isian",
    "PEMUTAKHIRAN_USAHA": "Pemutakhiran data usaha",
    "KOREKSI_STATUS": "Koreksi status",
    "PERUBAHAN_KEADAAN_USAHA": "Perubahan keadaan usaha",
    "DUPLIKAT_DITINJAU": "Kemungkinan duplikat ditinjau",
    "USAHA_BERBEDA_MENURUT_SUMBER": "Usaha berbeda menurut sumber",
    "PERLU_PENINJAUAN_STAF": "Perlu peninjauan staf",
    "IMPOR_SEBELUMNYA_KELIRU": "Impor sebelumnya keliru",
    "DIMINTA_DINAS": "Diminta dinas",
    "NIK_DAN_USAHA_SAMA": "NIK dan usaha sama",
    "KONFIRMASI_LAPANGAN": "Konfirmasi lapangan",
    "PEMILIK_ATAU_JENIS_BERBEDA": "Pemilik atau jenis usaha berbeda",
    "INFORMASI_BELUM_CUKUP": "Informasi belum cukup",
}


def _quoted(codes: tuple[str, ...]) -> str:
    return ", ".join(f"'{code}'" for code in codes)


def _reason_check_sql() -> str:
    parts = []
    for action, codes in REASONS_BY_ACTION.items():
        if not codes:
            allowed = "reason IS NULL"
        else:
            allowed = f"(reason IS NOT NULL AND reason IN ({_quoted(codes)}))"
            if action in REASON_OPTIONAL_ACTIONS:
                allowed = f"(reason IS NULL OR {allowed})"
        parts.append(f"(action = '{action}' AND {allowed})")
    return " OR ".join(parts)


def _target_check_sql() -> str:
    """Tepat satu sasaran sesuai tindakan; tindakan usaha juga wajib `revision_after`."""
    return (
        f"(action IN ({_quoted(BUSINESS_ACTIONS)}) AND business_id IS NOT NULL "
        "AND revision_after IS NOT NULL AND import_batch_id IS NULL "
        "AND duplicate_review_id IS NULL) OR "
        f"(action IN ({_quoted(IMPORT_ACTIONS)}) AND import_batch_id IS NOT NULL "
        "AND business_id IS NULL AND duplicate_review_id IS NULL) OR "
        f"(action IN ({_quoted(PAIR_ACTIONS)}) AND duplicate_review_id IS NOT NULL "
        "AND business_id IS NULL AND import_batch_id IS NULL)"
    )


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
        CheckConstraint(_target_check_sql(), name="target_matches_action"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    business_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("businesses.id"))
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    duplicate_review_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("duplicate_reviews.id")
    )
    action: Mapped[str] = mapped_column(Enum(*AUDIT_ACTIONS, name="audit_action"))
    actor_kind: Mapped[str] = mapped_column(Enum(*ACTOR_KINDS, name="audit_actor_kind"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    revision_before: Mapped[int | None] = mapped_column(Integer)
    revision_after: Mapped[int | None] = mapped_column(Integer)
    changes: Mapped[list] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
