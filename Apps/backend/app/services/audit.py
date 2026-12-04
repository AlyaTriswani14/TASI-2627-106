"""Pembentukan `changes` audit dan pencatatan kejadian (data-model.md kebijakan audit; KT-28).

Dimulai pada T107 (dipakai seed T027); diperluas pada T064 dan T067.

Aturan privasi: nilai lama/baru hanya untuk allowlist atribut terstruktur. Identitas pribadi hanya
ditandai `identity: true`; NIB, teks bebas, dan field lain (termasuk field baru) hanya ditandai
`redacted: true`. Tidak ada deteksi identitas berbasis tebakan pada teks bebas.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import (
    ACTOR_KINDS,
    AUDIT_ACTIONS,
    REASON_LABELS,
    REASON_OPTIONAL_ACTIONS,
    REASONS_BY_ACTION,
    AuditEvent,
)

# Atribut terstruktur yang nilainya boleh disalin ke audit (data-model.md).
VALUE_ALLOWLIST = frozenset(
    {
        "district_code",
        "village_code",
        "years_operating",
        "capital_idr",
        "annual_sales_band",
        "has_nib",
        "has_pirt",
        "has_halal",
        "marketing_channels",
        "training_history",
        "operational_status",
        "data_origin",
    }
)
IDENTITY_FIELDS = frozenset({"owner_name", "nik", "phone", "address"})

# Kolom metadata/turunan yang bukan atribut isian; tidak dicatat sebagai perubahan.
NOT_TRACKED = frozenset(
    {
        "id",
        "business_id",
        "revision",
        "created_at",
        "created_by",
        "updated_at",
        "updated_by",
        "last_verified_at",
        "verified_by",
        "standardization_status",
        "business_name_norm",
        "owner_name_norm",
    }
)

ACTOR_LABELS = {"SISTEM_DATA_AWAL": "sistem (data awal sintetis)"}

# Label Bahasa Indonesia ditetapkan aplikasi dari kode (contracts/api.md §3.4).
ACTION_LABELS: dict[str, str] = {
    "BUSINESS_CREATED": "Pendataan baru",
    "BUSINESS_UPDATED": "Perubahan data",
    "STATUS_CHANGED": "Perubahan status",
    "DUPLICATE_CONTINUED": "Lanjut setelah peringatan duplikat",
}

FIELD_LABELS: dict[str, str] = {
    "district_code": "Kecamatan",
    "village_code": "Desa",
    "owner_name": "Nama pengusaha",
    "nik": "NIK",
    "phone": "Telepon",
    "address": "Alamat",
    "business_name": "Nama usaha",
    "business_type_raw": "Jenis usaha",
    "main_product_description": "Deskripsi produk utama",
    "years_operating": "Lama usaha (tahun)",
    "capital_idr": "Modal (bukan omzet)",
    "annual_sales_band": "Kisaran penjualan tahunan",
    "has_nib": "Memiliki NIB",
    "nib": "Nomor NIB",
    "has_pirt": "Memiliki PIRT",
    "has_halal": "Memiliki sertifikat halal",
    "marketing_channels": "Saluran pemasaran",
    "training_history": "Riwayat pelatihan",
    "operational_status": "Status operasional",
    "data_origin": "Asal data",
    "explanation": "Penjelasan duplikat",
}


def action_label(action: str) -> str:
    return ACTION_LABELS.get(action, action)


def field_label(field: str) -> str:
    return FIELD_LABELS.get(field, "Atribut lain")


def reason_label(reason: str | None) -> str | None:
    if reason is None:
        return None
    return REASON_LABELS.get(reason, reason)


def actor_info(actor_kind: str, actor_user_id: uuid.UUID | None, display_name: str | None) -> dict:
    if actor_kind == "SISTEM_DATA_AWAL":
        return {"kind": "SISTEM_DATA_AWAL", "id": None, "display_name": ACTOR_LABELS[actor_kind]}
    return {
        "kind": actor_kind,
        "id": actor_user_id,
        "display_name": display_name or "Pengguna",
    }


def format_changes(changes: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Lengkapi setiap perubahan dengan `field_label` tanpa nilai di luar allowlist."""
    formatted: list[dict[str, Any]] = []
    for entry in changes:
        field = str(entry["field"])
        label = field_label(field)
        if entry.get("identity"):
            formatted.append({"field": field, "field_label": label, "identity": True})
        elif entry.get("redacted") or field not in VALUE_ALLOWLIST:
            formatted.append({"field": field, "field_label": label, "redacted": True})
        else:
            formatted.append(
                {
                    "field": field,
                    "field_label": label,
                    "old": entry.get("old"),
                    "new": entry.get("new"),
                }
            )
    return formatted


class AuditRuleError(ValueError):
    """Kejadian audit melanggar aturan tindakan/alasan/aktor."""


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def build_changes(before: Mapping[str, Any] | None, after: Mapping[str, Any]) -> list[dict]:
    """Daftar perubahan antara dua snapshot (usaha + identitas digabung).

    `before = None` berarti pembuatan: hanya field yang terisi yang dicatat, dengan `old = None`.
    """
    previous = before or {}
    fields = list(after.keys()) + [k for k in previous if k not in after]
    changes: list[dict] = []
    for name in fields:
        if name in NOT_TRACKED:
            continue
        old, new = previous.get(name), after.get(name)
        if before is None:
            if _is_empty(new):
                continue
        elif old == new:
            continue
        if name in VALUE_ALLOWLIST:
            changes.append({"field": name, "old": old, "new": new})
        elif name in IDENTITY_FIELDS:
            changes.append({"field": name, "identity": True})
        else:
            changes.append({"field": name, "redacted": True})
    return changes


def validate_reason(action: str, reason: str | None) -> None:
    """Kode alasan harus cocok dengan tindakan; NULL hanya untuk BUSINESS_UPDATED."""
    if action not in AUDIT_ACTIONS:
        raise AuditRuleError("Tindakan audit tidak dikenal.")
    if reason is None:
        if action in REASON_OPTIONAL_ACTIONS:
            return
        raise AuditRuleError("Alasan wajib untuk tindakan ini.")
    if reason not in REASONS_BY_ACTION[action]:
        raise AuditRuleError("Kode alasan tidak sesuai dengan tindakan.")


def _validate_actor(action: str, actor_kind: str, actor_user_id: uuid.UUID | None) -> None:
    if actor_kind not in ACTOR_KINDS:
        raise AuditRuleError("Jenis aktor tidak dikenal.")
    if actor_kind == "PENGGUNA" and actor_user_id is None:
        raise AuditRuleError("Aktor pengguna wajib memiliki ID pengguna.")
    if actor_kind == "SISTEM_DATA_AWAL":
        if actor_user_id is not None:
            raise AuditRuleError("Aktor sistem tidak memiliki ID pengguna.")
        if action != "BUSINESS_CREATED":
            raise AuditRuleError("Aktor sistem hanya untuk pembuatan data awal.")


def record_event(
    session: Session,
    *,
    business_id: uuid.UUID,
    action: str,
    actor_kind: str,
    actor_user_id: uuid.UUID | None,
    revision_before: int | None,
    revision_after: int,
    changes: list[dict],
    reason: str | None,
) -> AuditEvent:
    """Validasi lalu tambahkan satu kejadian audit ke sesi (commit oleh pemanggil)."""
    validate_reason(action, reason)
    _validate_actor(action, actor_kind, actor_user_id)
    event = AuditEvent(
        business_id=business_id,
        action=action,
        actor_kind=actor_kind,
        actor_user_id=actor_user_id,
        revision_before=revision_before,
        revision_after=revision_after,
        changes=changes,
        reason=reason,
    )
    session.add(event)
    return event
