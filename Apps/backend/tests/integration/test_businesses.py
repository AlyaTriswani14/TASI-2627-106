"""Tambah dan ubah usaha lewat API (T049; FR-010–FR-017, FR-021–FR-026, SC-003, contracts §3.4)."""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.revisions import BusinessRevision
from tests.conftest import DISTRICT_1, DISTRICT_2, VILLAGE_A, VILLAGE_A2, World


def new_payload(**overrides) -> dict:
    data = {
        "district_code": DISTRICT_1,
        "village_code": VILLAGE_A,
        "owner_name": "Pengusaha Contoh Formulir",
        "nik": "0999010101900123",
        "phone": "0800111222333",
        "address": "Jalan Contoh No. 7",
        "business_name": "Usaha Contoh Formulir",
        "business_type_raw": "anyaman pandan",
        "main_product_description": "tikar anyaman",
        "years_operating": 4,
        "capital_idr": 2_500_000,
        "annual_sales_band": None,
        "has_nib": True,
        "nib": "0123456789012",
        "has_pirt": None,
        "has_halal": None,
        "marketing_channels": [],
        "training_history": [],
    }
    data.update(overrides)
    return data


def key() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def create(client, **overrides):
    return client.post("/api/businesses", json=new_payload(**overrides), headers=key())


def fields(response) -> dict[str, str]:
    assert response.status_code == 422, response.text
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    return {f["field"]: f["message"] for f in body["fields"]}


def update_body(detail: dict, **overrides) -> dict:
    body = {k: detail[k] for k in new_payload()}
    body["revision"] = detail["revision"]
    body.update(overrides)
    return body


# --- Tambah ---------------------------------------------------------------------------------


def test_create_returns_detail_revision_1(world: World, as_user) -> None:
    response = create(as_user(world.users.operator_a))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["revision"] == 1
    assert body["operational_status"] == "AKTIF"
    assert body["data_origin"] == "ISIAN_FORMULIR"
    assert body["data_origin_label"] == "Isian formulir"
    assert body["standardization"] == {
        "status": "SIMULASI", "label": "Simulasi — belum distandardisasi",
    }
    assert body["last_verified_at"] is not None
    assert body["verified_by"] == {
        "id": str(world.users.operator_a.id),
        "display_name": world.users.operator_a.display_name,
    }
    assert body["village_name"] == "Desa Uji A"

    session = world.session
    session.expire_all()
    business = session.get(Business, uuid.UUID(body["id"]))
    assert business.created_by == world.users.operator_a.id
    assert business.business_name_norm == "usahacontohformulir"
    identity = session.get(BusinessIdentity, business.id)
    assert identity.owner_name_norm == "pengusahacontohformulir"
    revisions = session.scalars(
        select(BusinessRevision).where(BusinessRevision.business_id == business.id)
    ).all()
    assert [r.revision for r in revisions] == [1]
    assert revisions[0].created_by == world.users.operator_a.id
    assert "nik" not in revisions[0].business_snapshot
    assert revisions[0].identity_snapshot["nik"] == "0999010101900123"
    assert revisions[0].business_snapshot["revision"] == 1


def test_leading_zeros_round_trip(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    created = create(client, nik="0000000000000001", nib="0000000000001", phone="0000123")
    assert created.status_code == 201, created.text
    body = client.get(f"/api/businesses/{created.json()['id']}").json()
    assert body["nik"] == "0000000000000001"
    assert body["nib"] == "0000000000001"
    assert body["phone"] == "0000123"
    assert body["village_code"] == VILLAGE_A and body["district_code"] == DISTRICT_1


def test_empty_nib_accepted(world: World, as_user) -> None:
    response = create(as_user(world.users.operator_a), has_nib=None, nib=None)
    assert response.status_code == 201
    assert response.json()["nib"] is None


def test_empty_capital_rejected_not_stored_as_zero(world: World, as_user) -> None:
    response = create(as_user(world.users.operator_a), capital_idr=None)
    assert fields(response) == {"capital_idr": "Isian ini wajib diisi."}


@pytest.mark.parametrize("capital", ["2,5 jt", -5, 2.5])
def test_bad_capital_rejected_on_field(world: World, as_user, capital) -> None:
    response = create(as_user(world.users.operator_a), capital_idr=capital)
    assert set(fields(response)) == {"capital_idr"}


def test_region_pair_mismatch_rejected(world: World, as_user) -> None:
    response = create(as_user(world.users.operator_a), district_code=DISTRICT_2)
    assert set(fields(response)) == {"village_code"}


def test_operator_a_cannot_use_village_a2(world: World, as_user) -> None:
    response = create(as_user(world.users.operator_a), village_code=VILLAGE_A2)
    assert fields(response) == {"village_code": "Desa harus sama dengan desa penugasan Anda."}


def test_create_without_idempotency_key_rejected(world: World, as_user) -> None:
    response = as_user(world.users.operator_a).post("/api/businesses", json=new_payload())
    assert set(fields(response)) == {"Idempotency-Key"}
    assert world.session.scalar(select(func.count()).select_from(Business)) == 2


def test_create_rejects_operational_status(world: World, as_user) -> None:
    response = create(as_user(world.users.operator_a), operational_status="BERHENTI")
    assert fields(response) == {"operational_status": "Isian ini tidak dikenal."}


def test_failed_validation_stores_nothing(world: World, as_user) -> None:
    create(as_user(world.users.operator_a), nik="123")
    world.session.expire_all()
    assert world.session.scalar(select(func.count()).select_from(Business)) == 2
    assert world.session.scalar(select(func.count()).select_from(BusinessRevision)) == 0


# --- Ubah -----------------------------------------------------------------------------------


@pytest.fixture
def created(world: World, as_user) -> dict:
    response = create(as_user(world.users.operator_a))
    assert response.status_code == 201, response.text
    return response.json()


def test_update_increments_revision_and_values_read_back(
    world: World, as_user, created: dict
) -> None:
    client = as_user(world.users.operator_a)
    response = client.put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, capital_idr=3_000_000, business_name="Usaha Contoh Baru"),
        headers=key(),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["revision"] == 2
    assert body["updated_at"] is not None
    again = client.get(f"/api/businesses/{created['id']}").json()
    assert again["capital_idr"] == 3_000_000 and again["business_name"] == "Usaha Contoh Baru"
    assert again["revision"] == 2

    world.session.expire_all()
    business = world.session.get(Business, uuid.UUID(created["id"]))
    assert business.updated_by == world.users.operator_a.id
    assert business.business_name_norm == "usahacontohbaru"
    revisions = world.session.scalars(
        select(BusinessRevision)
        .where(BusinessRevision.business_id == business.id)
        .order_by(BusinessRevision.revision)
    ).all()
    assert [r.revision for r in revisions] == [1, 2]
    assert revisions[0].business_snapshot["capital_idr"] == 2_500_000
    assert revisions[1].business_snapshot["capital_idr"] == 3_000_000


def test_update_identity_change_kept_separate(world: World, as_user, created: dict) -> None:
    client = as_user(world.users.operator_a)
    response = client.put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, owner_name="Pengusaha Contoh Ganti", nik="0999010101900999"),
        headers=key(),
    )
    assert response.status_code == 200, response.text
    world.session.expire_all()
    identity = world.session.get(BusinessIdentity, uuid.UUID(created["id"]))
    assert identity.nik == "0999010101900999"
    assert identity.owner_name_norm == "pengusahacontohganti"
    latest = world.session.scalar(
        select(BusinessRevision).where(
            BusinessRevision.business_id == identity.business_id, BusinessRevision.revision == 2
        )
    )
    assert latest.identity_snapshot["nik"] == "0999010101900999"
    assert "owner_name" not in latest.business_snapshot


def test_update_with_stale_revision_conflicts(world: World, as_user, created: dict) -> None:
    first = as_user(world.users.operator_a)
    second = as_user(world.users.operator_a)
    ok = first.put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, business_name="Usaha Sesi Pertama"),
        headers=key(),
    )
    assert ok.status_code == 200
    stale = second.put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, business_name="Usaha Sesi Kedua"),
        headers=key(),
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"
    body = first.get(f"/api/businesses/{created['id']}").json()
    assert body["business_name"] == "Usaha Sesi Pertama" and body["revision"] == 2


def test_update_rejects_operational_status(world: World, as_user, created: dict) -> None:
    response = as_user(world.users.operator_a).put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, operational_status="BERHENTI"),
        headers=key(),
    )
    assert fields(response) == {"operational_status": "Isian ini tidak dikenal."}


def test_update_without_idempotency_key_rejected(world: World, as_user, created: dict) -> None:
    response = as_user(world.users.operator_a).put(
        f"/api/businesses/{created['id']}", json=update_body(created)
    )
    assert set(fields(response)) == {"Idempotency-Key"}


def test_delete_not_allowed(world: World, as_user, created: dict) -> None:
    response = as_user(world.users.operator_a).delete(f"/api/businesses/{created['id']}")
    assert response.status_code == 405
    world.session.expire_all()
    assert world.session.get(Business, uuid.UUID(created["id"])) is not None


def test_update_without_change_reason_accepted(world: World, as_user, created: dict) -> None:
    client = as_user(world.users.operator_a)
    body = update_body(created, years_operating=5)
    assert "change_reason" not in body
    response = client.put(f"/api/businesses/{created['id']}", json=body, headers=key())
    assert response.status_code == 200 and response.json()["revision"] == 2
    response = client.put(
        f"/api/businesses/{created['id']}",
        json=update_body(response.json(), years_operating=6, change_reason=None),
        headers=key(),
    )
    assert response.status_code == 200 and response.json()["revision"] == 3


@pytest.mark.parametrize("reason", ["KOREKSI_ISIAN", "PEMUTAKHIRAN_USAHA"])
def test_update_with_valid_change_reason(world: World, as_user, created: dict, reason) -> None:
    response = as_user(world.users.operator_a).put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, years_operating=9, change_reason=reason),
        headers=key(),
    )
    assert response.status_code == 200 and response.json()["revision"] == 2


@pytest.mark.parametrize(
    "reason", ["", "   ", "nama usaha salah ketik", "KOREKSI_STATUS", "PENDATAAN_BARU"]
)
def test_update_with_invalid_change_reason_changes_nothing(
    world: World, as_user, created: dict, reason: str
) -> None:
    client = as_user(world.users.operator_a)
    response = client.put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, years_operating=9, change_reason=reason),
        headers=key(),
    )
    assert set(fields(response)) == {"change_reason"}
    body = client.get(f"/api/businesses/{created['id']}").json()
    assert body["revision"] == 1 and body["years_operating"] == 4
    world.session.expire_all()
    assert world.session.scalar(select(func.count()).select_from(BusinessRevision)) == 1


def test_update_validation_runs_domain_rules(world: World, as_user, created: dict) -> None:
    response = as_user(world.users.operator_a).put(
        f"/api/businesses/{created['id']}",
        json=update_body(created, has_nib=False, nib="0123456789012"),
        headers=key(),
    )
    assert set(fields(response)) == {"nib"}


def test_update_seed_like_record_sets_verification(world: World, as_user) -> None:
    """Record tanpa verifikasi (mis. data awal) mendapat pemeriksa saat diubah operator."""
    client = as_user(world.users.operator_a)
    detail = client.get(f"/api/businesses/{world.businesses.a.id}").json()
    assert detail["last_verified_at"] is None
    body = {k: detail[k] for k in new_payload()} | {
        "revision": detail["revision"], "nik": "0999010101900001",
    }
    response = client.put(f"/api/businesses/{world.businesses.a.id}", json=body, headers=key())
    assert response.status_code == 200, response.text
    assert response.json()["last_verified_at"] is not None
    assert response.json()["verified_by"]["id"] == str(world.users.operator_a.id)
