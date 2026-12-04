"""Hak akses staf dinas (baca semua desa + filter wilayah) dan pimpinan (T090; FR-003, US5)."""

import uuid

from tests.conftest import DISTRICT_1, DISTRICT_2, VILLAGE_A2, VILLAGE_B, World
from tests.integration.test_businesses import new_payload


def test_staff_reads_all_villages_filters_and_cannot_write(world: World, as_user) -> None:
    # Tambah usaha di desa A2 agar filter district_code vs village_code teruji berbeda.
    a2 = world.add_business(
        VILLAGE_A2,
        DISTRICT_1,
        world.users.operator_a,
        business_name="Usaha Desa A2",
        owner_name="Pengusaha A2",
        nik="0999010201900001",
    )
    world.session.commit()

    staff = as_user(world.users.staf)

    all_ids = {item["id"] for item in staff.get("/api/businesses").json()["items"]}
    assert all_ids == {str(world.businesses.a.id), str(a2.id), str(world.businesses.b.id)}

    # Filter kecamatan 1 mencakup desa A dan desa A2.
    by_district = staff.get("/api/businesses", params={"district_code": DISTRICT_1})
    assert by_district.status_code == 200
    assert {item["id"] for item in by_district.json()["items"]} == {
        str(world.businesses.a.id),
        str(a2.id),
    }

    # Filter desa A2 hanya mengembalikan usaha desa A2; filter desa B hanya desa B.
    by_a2 = staff.get(
        "/api/businesses", params={"district_code": DISTRICT_1, "village_code": VILLAGE_A2}
    )
    assert [item["id"] for item in by_a2.json()["items"]] == [str(a2.id)]
    by_b = staff.get(
        "/api/businesses", params={"district_code": DISTRICT_2, "village_code": VILLAGE_B}
    )
    assert [item["id"] for item in by_b.json()["items"]] == [str(world.businesses.b.id)]

    # Detail dan riwayat audit di semua desa -> 200.
    for target_id in (world.businesses.a.id, world.businesses.b.id):
        assert staff.get(f"/api/businesses/{target_id}").status_code == 200
        assert staff.get(f"/api/businesses/{target_id}/audit-events").status_code == 200

    # Staf ditolak 403 pada semua aksi tulis.
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    assert staff.post("/api/businesses", json=new_payload(), headers=headers).status_code == 403
    assert (
        staff.put(
            f"/api/businesses/{world.businesses.a.id}",
            json=new_payload() | {"revision": 1},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 403
    )
    assert (
        staff.post(
            f"/api/businesses/{world.businesses.a.id}/status",
            json={"operational_status": "BERHENTI", "reason": "KOREKSI_STATUS", "revision": 1},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).status_code
        == 403
    )


def test_leader_only_reads_auth_me_and_is_denied_business_endpoints(world: World, as_user) -> None:
    leader = as_user(world.users.pimpinan)

    me = leader.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "PIMPINAN"

    # Pimpinan ditolak 403 pada daftar, pencarian, detail, audit-events, form-options, dan draf.
    denied_gets = [
        ("/api/businesses", {}),
        ("/api/businesses", {"q": "Usaha"}),
        (f"/api/businesses/{world.businesses.a.id}", {}),
        (f"/api/businesses/{world.businesses.a.id}/audit-events", {}),
        ("/api/reference/form-options", {}),
        ("/api/drafts", {}),
    ]
    for path, params in denied_gets:
        resp = leader.get(path, params=params)
        assert resp.status_code == 403, path
        assert resp.json()["error"]["code"] == "ACCESS_DENIED"

    assert leader.post("/api/drafts", json={"values": {}}).status_code == 403
