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
