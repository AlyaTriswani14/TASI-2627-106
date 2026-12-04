"""Pembentukan `changes` audit dan validasi kode alasan (T107; data-model.md, KT-28).

Diperluas pada T064 (label field, identitas tersisip pada seluruh teks bebas).
"""

import json
import uuid

import pytest

from app.models.audit import AUDIT_ACTIONS, REASONS_BY_ACTION
from app.services.audit import (
    ACTION_LABELS,
    FIELD_LABELS,
    AuditRuleError,
    action_label,
    build_changes,
    field_label,
    format_changes,
    record_event,
    validate_reason,
)

PRIVACY_MARKERS = [
    "Pengusaha Contoh Uji Privasi",
    "0999019999999999",
    "080099999999",
    "Jalan Uji Privasi 9",
]

BEFORE = {
    "id": "00000000-0000-0000-0000-000000000001",
    "revision": 1,
    "district_code": "99.99.01",
    "village_code": "99.99.01.2001",
    "business_name": "Usaha Lama",
    "business_type_raw": "tenun",
    "main_product_description": "Kain",
    "years_operating": 2,
    "capital_idr": 1000000,
    "annual_sales_band": None,
    "has_nib": True,
    "nib": "0100000000001",
    "has_pirt": False,
    "has_halal": None,
    "marketing_channels": [],
    "training_history": [],
    "operational_status": "AKTIF",
    "data_origin": "ISIAN_FORMULIR",
    "owner_name": "Pengusaha Lama",
    "nik": "0999010101900001",
    "phone": "080000000001",
    "address": "Alamat Lama",
}


def _by_field(changes: list[dict]) -> dict[str, dict]:
    return {c["field"]: c for c in changes}


def test_creation_records_allowlisted_values_and_markers() -> None:
    changes = _by_field(build_changes(None, BEFORE))

    assert changes["capital_idr"] == {"field": "capital_idr", "old": None, "new": 1000000}
    assert changes["data_origin"] == {"field": "data_origin", "old": None, "new": "ISIAN_FORMULIR"}
    assert changes["village_code"]["new"] == "99.99.01.2001"
    for identity_field in ("owner_name", "nik", "phone", "address"):
        assert changes[identity_field] == {"field": identity_field, "identity": True}
    for free_field in ("nib", "business_name", "business_type_raw", "main_product_description"):
        assert changes[free_field] == {"field": free_field, "redacted": True}
    # Metadata dan nilai kosong tidak dicatat sebagai perubahan.
    for skipped in ("id", "revision", "annual_sales_band", "has_halal", "marketing_channels"):
        assert skipped not in changes


def test_update_records_only_changed_fields() -> None:
    after = dict(BEFORE, revision=2, capital_idr=2500000, nik="0999010101900002",
                 business_name="Usaha Baru", kolom_baru="nilai apa pun")
    changes = build_changes(BEFORE, after)

    assert _by_field(changes) == {
        "capital_idr": {"field": "capital_idr", "old": 1000000, "new": 2500000},
        "nik": {"field": "nik", "identity": True},
        "business_name": {"field": "business_name", "redacted": True},
        # Field baru tertutup secara bawaan.
        "kolom_baru": {"field": "kolom_baru", "redacted": True},
    }


def test_no_change_gives_empty_list() -> None:
    assert build_changes(BEFORE, dict(BEFORE)) == []


def test_injected_identity_never_copied() -> None:
    marker = " ".join(PRIVACY_MARKERS)
    after = dict(
        BEFORE,
        business_name=f"Usaha {marker}",
        business_type_raw=marker,
        main_product_description=marker,
        owner_name=PRIVACY_MARKERS[0],
        nik=PRIVACY_MARKERS[1],
        phone=PRIVACY_MARKERS[2],
        address=PRIVACY_MARKERS[3],
    )
    for before in (None, BEFORE):
        dumped = json.dumps(build_changes(before, after))
        for value in PRIVACY_MARKERS:
            assert value not in dumped


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("BUSINESS_CREATED", "PENDATAAN_BARU"),
        ("BUSINESS_CREATED", "DATA_AWAL_SINTETIS"),
        ("BUSINESS_UPDATED", None),
        ("BUSINESS_UPDATED", "KOREKSI_ISIAN"),
        ("BUSINESS_UPDATED", "PEMUTAKHIRAN_USAHA"),
        ("STATUS_CHANGED", "KOREKSI_STATUS"),
        ("STATUS_CHANGED", "PERUBAHAN_KEADAAN_USAHA"),
        ("DUPLICATE_CONTINUED", "DUPLIKAT_DITINJAU"),
    ],
)
def test_valid_reason_accepted(action: str, reason: str | None) -> None:
    validate_reason(action, reason)


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("BUSINESS_CREATED", None),
        ("STATUS_CHANGED", None),
        ("DUPLICATE_CONTINUED", None),
        ("BUSINESS_UPDATED", ""),
        ("BUSINESS_UPDATED", "  "),
        ("BUSINESS_UPDATED", "alasan teks bebas"),
        ("STATUS_CHANGED", "KOREKSI_ISIAN"),
        ("BUSINESS_CREATED", "DUPLIKAT_DITINJAU"),
        ("TINDAKAN_LAIN", "PENDATAAN_BARU"),
    ],
)
def test_invalid_reason_rejected(action: str, reason: str | None) -> None:
    with pytest.raises(AuditRuleError):
        validate_reason(action, reason)


class _FakeSession:
    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj: object) -> None:
        self.added.append(obj)


def test_record_event_system_actor() -> None:
    session = _FakeSession()
    business_id = uuid.uuid4()
    event = record_event(
        session,  # type: ignore[arg-type]
        business_id=business_id,
        action="BUSINESS_CREATED",
        actor_kind="SISTEM_DATA_AWAL",
        actor_user_id=None,
        revision_before=None,
        revision_after=1,
        changes=[],
        reason="DATA_AWAL_SINTETIS",
    )
    assert session.added == [event]
    assert event.actor_kind == "SISTEM_DATA_AWAL" and event.actor_user_id is None


@pytest.mark.parametrize(
    ("action", "actor_kind", "actor_user_id"),
    [
        ("BUSINESS_CREATED", "SISTEM_DATA_AWAL", uuid.uuid4()),
        ("BUSINESS_UPDATED", "SISTEM_DATA_AWAL", None),
        ("BUSINESS_CREATED", "PENGGUNA", None),
    ],
)
def test_record_event_rejects_inconsistent_actor(
    action: str, actor_kind: str, actor_user_id: uuid.UUID | None
) -> None:
    session = _FakeSession()
    with pytest.raises(AuditRuleError):
        record_event(
            session,  # type: ignore[arg-type]
            business_id=uuid.uuid4(),
            action=action,
            actor_kind=actor_kind,
            actor_user_id=actor_user_id,
            revision_before=None,
            revision_after=1,
            changes=[],
            reason="DATA_AWAL_SINTETIS" if action == "BUSINESS_CREATED" else None,
        )
    assert session.added == []


def test_record_event_rejects_invalid_reason_without_writing() -> None:
    session = _FakeSession()
    with pytest.raises(AuditRuleError):
        record_event(
            session,  # type: ignore[arg-type]
            business_id=uuid.uuid4(),
            action="STATUS_CHANGED",
            actor_kind="PENGGUNA",
            actor_user_id=uuid.uuid4(),
            revision_before=1,
            revision_after=2,
            changes=[],
            reason=None,
        )
    assert session.added == []


def test_action_and_field_labels_are_indonesian() -> None:
    assert set(ACTION_LABELS) == set(AUDIT_ACTIONS)
    for action in AUDIT_ACTIONS:
        assert action_label(action).strip()
    assert set(REASONS_BY_ACTION) == set(AUDIT_ACTIONS)

    known_fields = (
        "district_code", "village_code", "owner_name", "nik", "phone", "address",
        "business_name", "business_type_raw", "main_product_description",
        "years_operating", "capital_idr", "annual_sales_band", "has_nib", "nib",
        "has_pirt", "has_halal", "marketing_channels", "training_history",
        "operational_status", "data_origin",
    )
    for name in known_fields:
        assert name in FIELD_LABELS
        assert field_label(name).strip()

    # Field baru atau tak dikenal memakai label Bahasa Indonesia tanpa membocorkan nama kolom.
    assert field_label("kolom_baru_tak_dikenal") == "Atribut lain"


def test_format_changes_attaches_field_label_without_leaking_free_text() -> None:
    marker = " ".join(PRIVACY_MARKERS)
    after = dict(
        BEFORE,
        capital_idr=3_000_000,
        owner_name=PRIVACY_MARKERS[0],
        nik=PRIVACY_MARKERS[1],
        phone=PRIVACY_MARKERS[2],
        address=PRIVACY_MARKERS[3],
        nib="0199999999999",
        business_name=f"Usaha {marker}",
        business_type_raw=marker,
        main_product_description=marker,
        explanation=f"Penjelasan bebas berisi {marker}",
        kolom_baru=f"Kolom {marker}",
    )
    raw_changes = build_changes(BEFORE, after)
    presented = format_changes(raw_changes)
    by_field = {item["field"]: item for item in presented}

    assert by_field["capital_idr"] == {
        "field": "capital_idr",
        "field_label": FIELD_LABELS["capital_idr"],
        "old": 1_000_000,
        "new": 3_000_000,
    }
    for identity_field in ("owner_name", "nik", "phone", "address"):
        assert by_field[identity_field] == {
            "field": identity_field,
            "field_label": FIELD_LABELS[identity_field],
            "identity": True,
        }
    for redacted_field in (
        "nib",
        "business_name",
        "business_type_raw",
        "main_product_description",
        "explanation",
        "kolom_baru",
    ):
        assert by_field[redacted_field]["redacted"] is True
        assert by_field[redacted_field]["field_label"].strip()
        assert "old" not in by_field[redacted_field]
        assert "new" not in by_field[redacted_field]

    dumped = json.dumps(presented, ensure_ascii=False)
    for secret in (*PRIVACY_MARKERS, "0199999999999", "Penjelasan bebas", "Kolom "):
        assert secret not in dumped
