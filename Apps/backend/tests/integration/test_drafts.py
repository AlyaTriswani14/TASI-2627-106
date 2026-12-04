"""Draf formulir server milik operator (T080; FR-030, contracts §3.5, data-model.md)."""

import uuid

from sqlalchemy import func, select

from app.models.businesses import Business
from app.models.drafts import FormDraft
from tests.conftest import DISTRICT_1, DISTRICT_2, VILLAGE_A, VILLAGE_A2, VILLAGE_B, World
from tests.integration.test_businesses import new_payload


def _raw_values(**overrides) -> dict:
    data = {
        "district_code": DISTRICT_1,
        "village_code": VILLAGE_A,
        "owner_name": "Pengusaha Draf Contoh",
        "nik": "0999010101904444",
        "phone": "0800444555666",
        "address": "Jalan Draf No. 4",
        "business_name": "Usaha Draf Tenun",
        "business_type_raw": "tenun ulos",
        "main_product_description": "",
        "years_operating": "",
        "capital_idr": "",
        "annual_sales_band": "",
        "has_nib": "",
        "nib": "",
        "has_pirt": "",
        "has_halal": "",
        "marketing_channels": [],
        "training_history": [],
    }
    data.update(overrides)
    return data


def test_draft_crud_separates_identity_and_never_appears_in_business_list(
    world: World, as_user
) -> None:
    client = as_user(world.users.operator_a)

    created = client.post("/api/drafts", json={"values": _raw_values()})
    assert created.status_code == 201, created.text
    body = created.json()
    draft_id = uuid.UUID(body["id"])
    assert body["revision"] == 1
    assert body["warnings"] == []

    # Identitas tersimpan di identity_payload, bukan business_payload.
    world.session.expire_all()
    draft = world.session.get(FormDraft, draft_id)
    assert draft is not None
    assert set(draft.identity_payload) == {"owner_name", "nik", "phone", "address"}
    assert "nik" not in draft.business_payload
    assert "owner_name" not in draft.business_payload
    assert draft.identity_payload["nik"] == "0999010101904444"

    # Draf tidak muncul di daftar UMKM.
    listed_biz = client.get("/api/businesses", params={"q": "Usaha Draf Tenun"}).json()
    assert listed_biz["items"] == []

    # Daftar draf memuat label nama usaha; bila kosong -> "Draf tanpa nama".
    listed_drafts = client.get("/api/drafts")
    assert listed_drafts.status_code == 200
    assert listed_drafts.json()["items"][0]["label"] == "Usaha Draf Tenun"

    # Baca detail draf.
    got = client.get(f"/api/drafts/{draft_id}")
    assert got.status_code == 200
    assert got.json()["values"]["nik"] == "0999010101904444"

    # Ubah draf (revisi naik, tanpa nama -> label fallback).
    updated = client.put(
        f"/api/drafts/{draft_id}",
        json={"values": _raw_values(business_name=""), "revision": 1},
    )
    assert updated.status_code == 200
    assert updated.json()["revision"] == 2
    assert client.get("/api/drafts").json()["items"][0]["label"] == "Draf tanpa nama"

    # Revisi draf lama -> 409 REVISION_CONFLICT.
    stale = client.put(
        f"/api/drafts/{draft_id}",
        json={"values": _raw_values(business_name="Baru"), "revision": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"

    # Hapus draf.
    deleted = client.delete(f"/api/drafts/{draft_id}")
    assert deleted.status_code == 204
    assert client.get("/api/drafts").json()["items"] == []


def test_draft_accepts_invalid_format_with_warnings(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    resp = client.post(
        "/api/drafts",
        json={
            "values": _raw_values(
                nik="123",
                capital_idr="2,5 jt",
                has_nib="tidak",
                nib="0123456789012",
            )
        },
    )
    assert resp.status_code == 201, resp.text
    warnings = {w["field"]: w["message"] for w in resp.json()["warnings"]}
    assert {"nik", "capital_idr", "nib"} <= set(warnings)


def test_submit_with_draft_id_keeps_draft_on_422_and_deletes_on_success(
    world: World, as_user
) -> None:
    client = as_user(world.users.operator_a)
    draft_id = client.post("/api/drafts", json={"values": _raw_values()}).json()["id"]

    # Modal kosong -> 422 dan draf tetap ada.
    failed = client.post(
        "/api/businesses",
        json=new_payload(capital_idr=None, draft_id=draft_id),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert failed.status_code == 422
    assert client.get(f"/api/drafts/{draft_id}").status_code == 200

    # Kirim valid dengan draft_id -> 201 dan draf terhapus dalam transaksi yang sama.
    ok = client.post(
        "/api/businesses",
        json=new_payload(capital_idr=2_500_000, nik="0999010101904444", draft_id=draft_id),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert ok.status_code == 201, ok.text
    assert client.get(f"/api/drafts/{draft_id}").status_code == 404
    world.session.expire_all()
    assert world.session.scalar(select(func.count()).select_from(FormDraft)) == 0


def test_update_business_with_draft_id_deletes_draft_on_success(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    biz = world.businesses.a
    draft_resp = client.post(
        "/api/drafts",
        json={
            "business_id": str(biz.id),
            "base_revision": 1,
            "values": _raw_values(business_name="Usaha Diperbarui"),
        },
    )
    assert draft_resp.status_code == 201
    draft_id = draft_resp.json()["id"]

    put = client.put(
        f"/api/businesses/{biz.id}",
        json=new_payload(
            business_name="Usaha Diperbarui",
            nik="0999010101900001",
            capital_idr=3_000_000,
        )
        | {"revision": 1, "draft_id": draft_id},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert put.status_code == 200, put.text
    assert client.get(f"/api/drafts/{draft_id}").status_code == 404


def test_draft_rejects_oversized_payload_other_village_and_out_of_scope_business(
    world: World, as_user
) -> None:
    client = as_user(world.users.operator_a)

    # > 64 KB ditolak.
    huge = client.post(
        "/api/drafts",
        json={"values": _raw_values(main_product_description="x" * 70_000)},
    )
    assert huge.status_code == 422

    # Desa di luar penugasan ditolak (desa B maupun desa A2 di kecamatan sama).
    for other_district, other_village in ((DISTRICT_2, VILLAGE_B), (DISTRICT_1, VILLAGE_A2)):
        bad_village = client.post(
            "/api/drafts",
            json={"values": _raw_values(district_code=other_district, village_code=other_village)},
        )
        assert bad_village.status_code == 422

    # business_id di luar cakupan -> 404.
    bad_biz = client.post(
        "/api/drafts",
        json={
            "business_id": str(world.businesses.b.id),
            "base_revision": 1,
            "values": _raw_values(),
        },
    )
    assert bad_biz.status_code == 404
    assert world.session.scalar(select(func.count()).select_from(Business)) == 2
