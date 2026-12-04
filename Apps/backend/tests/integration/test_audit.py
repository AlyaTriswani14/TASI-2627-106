"""Jejak audit pembuatan, pembaruan, dan perubahan status usaha (T065; FR-027–FR-029, SC-007)."""

import json
import uuid

import pytest
from sqlalchemy import select

from app.models.audit import AuditEvent
from app.models.revisions import BusinessRevision
from tests.conftest import DISTRICT_1, VILLAGE_A, World
from tests.integration.test_businesses import create, new_payload, update_body
from tests.integration.test_status import change

SYNTHETIC_MARKERS = [
    "Pengusaha Khusus Uji Audit",
    "0999018888888888",
    "080088887777",
    "Jalan Uji Privasi Audit No. 12",
]
SYNTHETIC_NIB = "0123456789999"


def _with_markers_in_free_text() -> str:
    return " / ".join(SYNTHETIC_MARKERS)


def test_audit_lifecycle_create_update_status_and_privacy(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    marker_text = _with_markers_in_free_text()

    # 1. Buat usaha baru dengan identitas sintetis tersisip pada seluruh teks bebas.
    created = create(
        client,
        owner_name=SYNTHETIC_MARKERS[0],
        nik=SYNTHETIC_MARKERS[1],
        phone=SYNTHETIC_MARKERS[2],
        address=SYNTHETIC_MARKERS[3],
        business_name=f"Usaha Audit Rahasia {marker_text}",
        business_type_raw=f"tenun ulos rahasia {marker_text}",
        main_product_description=f"deskripsi barang rahasia {marker_text}",
        nib=SYNTHETIC_NIB,
        has_nib=True,
        capital_idr=2_500_000,
    )
    assert created.status_code == 201, created.text
    detail_1 = created.json()
    business_id = uuid.UUID(detail_1["id"])

    # 2. Ubah usaha tanpa memilih alasan (change_reason NULL) + ubah identitas & teks bebas.
    updated_no_reason = client.put(
        f"/api/businesses/{business_id}",
        json=update_body(
            detail_1,
            capital_idr=3_000_000,
            nik="0999017777777777",
            business_name=f"Usaha Revisi 2 {marker_text}",
        ),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert updated_no_reason.status_code == 200, updated_no_reason.text
    detail_2 = updated_no_reason.json()

    # 3. Ubah usaha dengan alasan terstruktur.
    updated_with_reason = client.put(
        f"/api/businesses/{business_id}",
        json=update_body(
            detail_2,
            years_operating=7,
            owner_name="Pengusaha Revisi 3",
            change_reason="KOREKSI_ISIAN",
        ),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert updated_with_reason.status_code == 200, updated_with_reason.text

    # 4. Ubah status operasional dengan alasan wajib.
    status_resp = change(
        client,
        business_id,
        operational_status="BERHENTI",
        reason="PERUBAHAN_KEADAAN_USAHA",
        revision=3,
    )
    assert status_resp.status_code == 200, status_resp.text

    # Periksa baris DB audit_events dan keutuhan business_revisions.
    world.session.expire_all()
    events = world.session.scalars(
        select(AuditEvent)
        .where(AuditEvent.business_id == business_id)
        .order_by(AuditEvent.occurred_at.asc(), AuditEvent.id.asc())
    ).all()
    assert [e.action for e in events] == [
        "BUSINESS_CREATED",
        "BUSINESS_UPDATED",
        "BUSINESS_UPDATED",
        "STATUS_CHANGED",
    ]
    assert [(e.revision_before, e.revision_after, e.reason) for e in events] == [
        (None, 1, "PENDATAAN_BARU"),
        (1, 2, None),
        (2, 3, "KOREKSI_ISIAN"),
        (3, 4, "PERUBAHAN_KEADAAN_USAHA"),
    ]
    assert all(
        e.actor_kind == "PENGGUNA" and e.actor_user_id == world.users.operator_a.id for e in events
    )

    # Snapshot revisi tetap menyimpan data lengkap di penyimpanan terbatas.
    revisions = world.session.scalars(
        select(BusinessRevision)
        .where(BusinessRevision.business_id == business_id)
        .order_by(BusinessRevision.revision.asc())
    ).all()
    assert [r.revision for r in revisions] == [1, 2, 3, 4]
    assert revisions[0].identity_snapshot["nik"] == SYNTHETIC_MARKERS[1]
    assert revisions[0].business_snapshot["nib"] == SYNTHETIC_NIB

    # Periksa GET /api/businesses/{id}/audit-events.
    history = client.get(f"/api/businesses/{business_id}/audit-events")
    assert history.status_code == 200, history.text
    items = history.json()["items"]
    assert len(items) == 4
    assert [(item["revision_before"], item["revision_after"]) for item in items] == [
        (None, 1),
        (1, 2),
        (2, 3),
        (3, 4),
    ]
    assert items[0]["reason"] == "PENDATAAN_BARU" and items[0]["reason_label"] == "Pendataan baru"
    assert items[1]["reason"] is None and items[1]["reason_label"] is None
    assert items[2]["reason"] == "KOREKSI_ISIAN" and items[2]["reason_label"]
    assert items[3]["reason"] == "PERUBAHAN_KEADAAN_USAHA" and items[3]["reason_label"]

    for item in items:
        assert item["action_label"]
        assert item["actor"] == {
            "kind": "PENGGUNA",
            "id": str(world.users.operator_a.id),
            "display_name": world.users.operator_a.display_name,
        }
        for ch in item["changes"]:
            assert ch["field_label"]

    update_changes = {ch["field"]: ch for ch in items[1]["changes"]}
    assert update_changes["capital_idr"]["old"] == 2_500_000
    assert update_changes["capital_idr"]["new"] == 3_000_000
    assert update_changes["nik"] == {"field": "nik", "field_label": "NIK", "identity": True}
    assert update_changes["business_name"]["redacted"] is True
    assert "old" not in update_changes["business_name"]

    status_changes = {ch["field"]: ch for ch in items[3]["changes"]}
    assert status_changes["operational_status"]["old"] == "AKTIF"
    assert status_changes["operational_status"]["new"] == "BERHENTI"

    # Pastikan tidak ada penanda sensitif, teks bebas, atau NIB pada kolom DB audit maupun API.
    raw_db_dump = json.dumps(
        [{"changes": e.changes, "reason": e.reason} for e in events], ensure_ascii=False
    )
    raw_api_dump = json.dumps(history.json(), ensure_ascii=False)
    forbidden = [
        *SYNTHETIC_MARKERS,
        "0999017777777777",
        "Pengusaha Revisi 3",
        SYNTHETIC_NIB,
        "Usaha Audit Rahasia",
        "Usaha Revisi 2",
        "tenun ulos rahasia",
        "deskripsi barang rahasia",
    ]
    for blob in (raw_db_dump, raw_api_dump):
        for secret in forbidden:
            assert secret not in blob


def test_audit_system_actor_represented_correctly(world: World, as_user) -> None:
    business = world.businesses.a
    world.session.add(
        AuditEvent(
            business_id=business.id,
            action="BUSINESS_CREATED",
            actor_kind="SISTEM_DATA_AWAL",
            actor_user_id=None,
            revision_before=None,
            revision_after=1,
            changes=[{"field": "data_origin", "old": None, "new": "DATA_AWAL_SINTETIS"}],
            reason="DATA_AWAL_SINTETIS",
        )
    )
    world.session.commit()

    response = as_user(world.users.operator_a).get(f"/api/businesses/{business.id}/audit-events")
    assert response.status_code == 200, response.text
    (item,) = response.json()["items"]
    assert item["actor"] == {
        "kind": "SISTEM_DATA_AWAL",
        "id": None,
        "display_name": "sistem (data awal sintetis)",
    }
    assert item["reason"] == "DATA_AWAL_SINTETIS"
    assert item["reason_label"] == "Data awal sintetis"


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_audit_events_write_methods_not_allowed(world: World, as_user, method: str) -> None:
    client = as_user(world.users.operator_a)
    response = client.request(method, f"/api/businesses/{world.businesses.a.id}/audit-events")
    assert response.status_code == 405


def test_audit_events_empty_list_when_no_events(world: World, as_user) -> None:
    # Record fixture `world.businesses.a` dibuat lewat ORM tanpa event awal.
    response = as_user(world.users.operator_a).get(
        f"/api/businesses/{world.businesses.a.id}/audit-events"
    )
    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_update_no_change_payload_still_valid_or_recorded(world: World, as_user) -> None:
    """Pembaruan nilai sama tetap mencatat kejadian dengan changes=[] dan menaikkan revisi."""
    client = as_user(world.users.operator_a)
    created = client.post(
        "/api/businesses",
        json=new_payload(district_code=DISTRICT_1, village_code=VILLAGE_A),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert created.status_code == 201
    detail = created.json()
    put = client.put(
        f"/api/businesses/{detail['id']}",
        json=update_body(detail),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert put.status_code == 200
    items = client.get(f"/api/businesses/{detail['id']}/audit-events").json()["items"]
    assert [i["action"] for i in items] == ["BUSINESS_CREATED", "BUSINESS_UPDATED"]
    assert items[1]["changes"] == []
