"""Pembentukan `changes` audit dan pencatatan kejadian (data-model.md kebijakan audit; KT-28).

Dimulai pada T107 (dipakai seed T027); diperluas pada T064 dan T067.

Aturan privasi: nilai lama/baru hanya untuk allowlist atribut terstruktur. Identitas pribadi hanya
ditandai `identity: true`; NIB, teks bebas, dan field lain (termasuk field baru) hanya ditandai
`redacted: true`. Tidak ada deteksi identitas berbasis tebakan pada teks bebas.

Fitur 002 (R17, data-model 002 §9): kejadian batch impor hanya memuat hitungan
(`BATCH_COUNT_FIELDS`), kejadian penandaan pasangan hanya `{"field": "staff_status", "old", "new"}`.
Nama berkas, nama sheet, isi header, dan nilai sel tidak pernah masuk audit.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import (
    ACTOR_KINDS,
    AUDIT_ACTIONS,
    IMPORT_ACTIONS,
    PAIR_ACTIONS,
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
        # Fitur 002 (data-model 002 §9).
        "scale_by_capital",
        "scale_by_sales",
        "import_incomplete",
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
        # Fitur 002: rujukan asal impor dan nilai turunan (kunci, versi aturan, waktu hitung).
        "import_batch_id",
        "import_row_id",
        "business_type_key",
        "owner_name_key",
        "capital_rule_version",
        "scale_by_capital_reason",
        "scale_by_sales_reason",
        "scale_rule_version_id",
        "scale_computed_at",
        "scale_logic_version",
    }
)
# Hitungan yang boleh dicatat pada kejadian batch impor.
BATCH_COUNT_FIELDS = frozenset(
    {"rows_imported", "rows_excluded", "rows_with_findings", "rows_problem"}
)

ACTOR_LABELS = {"SISTEM_DATA_AWAL": "sistem (data awal sintetis)"}

# Label Bahasa Indonesia ditetapkan aplikasi dari kode (contracts/api.md §3.4).
ACTION_LABELS: dict[str, str] = {
    "BUSINESS_CREATED": "Pendataan baru",
    "BUSINESS_UPDATED": "Perubahan data",
    "STATUS_CHANGED": "Perubahan status",
    "DUPLICATE_CONTINUED": "Lanjut setelah peringatan duplikat",
    "IMPORT_UPLOADED": "Berkas impor diunggah",
    "IMPORT_REIMPORT_CONTINUED": "Impor ulang dilanjutkan",
    "IMPORT_COMMITTED": "Impor dikonfirmasi",
    "IMPORT_CANCELLED": "Impor dibatalkan",
    "DUPLICATE_PAIR_MARKED": "Pasangan duplikat ditandai staf",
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
    "scale_by_capital": "Skala menurut modal",
    "scale_by_sales": "Skala menurut penjualan",
    "import_incomplete": "Data impor belum lengkap",
    "capital_source_text": "Teks sumber modal",
    "capital_origin": "Asal nilai modal",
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
    if not REASONS_BY_ACTION[action]:
        if reason is not None:
            raise AuditRuleError("Tindakan ini tidak memakai alasan.")
        return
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


def batch_counts(counts: Mapping[str, int]) -> list[dict]:
    """`changes` kejadian batch: hanya hitungan dari daftar tertutup, berupa bilangan bulat ≥ 0."""
    entries: list[dict] = []
    for name, value in counts.items():
        if name not in BATCH_COUNT_FIELDS:
            raise AuditRuleError("Hitungan batch tidak dikenal.")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise AuditRuleError("Hitungan batch harus bilangan bulat tidak negatif.")
        entries.append({"field": name, "count": value})
    return entries


def record_batch_event(
    session: Session,
    *,
    import_batch_id: uuid.UUID,
    action: str,
    actor_user_id: uuid.UUID,
    counts: Mapping[str, int] | None = None,
    reason: str | None = None,
) -> AuditEvent:
    """Kejadian audit batch impor (sasaran `import_batch_id`); `changes` hanya hitungan."""
    if action not in IMPORT_ACTIONS:
        raise AuditRuleError("Tindakan bukan tindakan batch impor.")
    validate_reason(action, reason)
    event = AuditEvent(
        import_batch_id=import_batch_id,
        action=action,
        actor_kind="PENGGUNA",
        actor_user_id=actor_user_id,
        revision_before=None,
        revision_after=None,
        changes=batch_counts(counts or {}),
        reason=reason,
    )
    session.add(event)
    return event


def record_pair_event(
    session: Session,
    *,
    duplicate_review_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    old_status: str,
    new_status: str,
    reason: str,
) -> AuditEvent:
    """Kejadian penandaan pasangan duplikat; `changes` hanya status lama/baru."""
    action = PAIR_ACTIONS[0]
    validate_reason(action, reason)
    event = AuditEvent(
        duplicate_review_id=duplicate_review_id,
        action=action,
        actor_kind="PENGGUNA",
        actor_user_id=actor_user_id,
        revision_before=None,
        revision_after=None,
        changes=[{"field": "staff_status", "old": old_status, "new": new_status}],
        reason=reason,
    )
    session.add(event)
    return event
