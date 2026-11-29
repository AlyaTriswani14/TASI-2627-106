"""Matriks akses desa, baris baca (T036; contracts/api.md §4, research R6, FR-002–FR-005, FR-029a).

Baris tulis (PUT, status, audit-events, duplicate-checks, draf) ditambahkan sebelum endpointnya
dibuat (T051, T065, T073, T081).
"""

import uuid

import pytest

from tests.conftest import (
    DISTRICT_1,
    VILLAGE_A,
    VILLAGE_B,
    AppLogCapture,
    World,
    access_denied_lines,
)

# Penanda yang hanya ada di desa A (sintetis).
OWNER_A = "Pengusaha Khusus Penanda A"
BUSINESS_A = "Usaha Khusus Penanda A"
NIK_A = "0999010101900077"

ROLE_MESSAGE = "Peran Anda tidak memiliki akses ke halaman atau tindakan ini."
NOT_FOUND = {
    "error": {
        "code": "ACCESS_DENIED",
        "message": "Data tidak ditemukan atau Anda tidak berhak mengaksesnya.",
    }
}


@pytest.fixture
def w(world: World) -> World:
    world.businesses.a_special = world.add_business(
        VILLAGE_A,
        DISTRICT_1,
        world.users.operator_a,
        business_name=BUSINESS_A,
        owner_name=OWNER_A,
        nik=NIK_A,
    )
    world.session.commit()
    return world


def _ids(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def _list_requests(w: World) -> list[tuple[str, dict]]:
    return [
        ("/api/businesses", {}),
        ("/api/businesses", {"q": OWNER_A}),
        ("/api/businesses", {"q": NIK_A}),
        (f"/api/businesses/{w.businesses.a_special.id}", {}),
    ]


# --- Operator desa (kontrol positif) ---------------------------------------------------------


def test_operator_a_lists_only_village_a(w: World, as_user) -> None:
    client = as_user(w.users.operator_a)
    assert _ids(client.get("/api/businesses")) == {
        str(w.businesses.a.id),
        str(w.businesses.a_special.id),
    }
    assert _ids(client.get("/api/businesses", params={"q": NIK_A})) == {
        str(w.businesses.a_special.id)
    }
    assert _ids(client.get("/api/businesses", params={"q": "khusus penanda"})) == {
        str(w.businesses.a_special.id)
    }


def test_operator_a_reads_own_detail(w: World, as_user) -> None:
    response = as_user(w.users.operator_a).get(f"/api/businesses/{w.businesses.a_special.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["nik"] == NIK_A and body["owner_name"] == OWNER_A
    assert body["village_code"] == VILLAGE_A


# --- Operator desa B atas record desa A ------------------------------------------------------


def test_operator_b_list_has_no_village_a_items(w: World, as_user) -> None:
    ids = _ids(as_user(w.users.operator_b).get("/api/businesses"))
    assert ids == {str(w.businesses.b.id)}


@pytest.mark.parametrize("q", [OWNER_A, BUSINESS_A, NIK_A, "Khusus Penanda", "penanda a"])
def test_operator_b_search_village_a_is_empty(w: World, as_user, q: str) -> None:
    response = as_user(w.users.operator_b).get("/api/businesses", params={"q": q})
    assert response.status_code == 200
    assert response.json()["items"] == [] and response.json()["total"] == 0


def test_operator_b_village_filter_is_ignored(w: World, as_user) -> None:
    client = as_user(w.users.operator_b)
    params = {"village_code": VILLAGE_A, "district_code": DISTRICT_1}
    assert _ids(client.get("/api/businesses", params=params)) == {str(w.businesses.b.id)}
    params["q"] = NIK_A
    assert _ids(client.get("/api/businesses", params=params)) == set()


def test_operator_b_detail_of_village_a_identical_to_missing(w: World, as_user) -> None:
    client = as_user(w.users.operator_b)
    other_village = client.get(f"/api/businesses/{w.businesses.a_special.id}")
    missing = client.get(f"/api/businesses/{uuid.uuid4()}")

    for response in (other_village, missing):
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    assert other_village.content == missing.content
    assert other_village.headers["content-type"] == missing.headers["content-type"]
    assert other_village.headers["content-length"] == missing.headers["content-length"]
    assert OWNER_A not in other_village.text and NIK_A not in other_village.text


def test_operator_b_reads_own_detail(w: World, as_user) -> None:
    response = as_user(w.users.operator_b).get(f"/api/businesses/{w.businesses.b.id}")
    assert response.status_code == 200


# --- Peran lain dan tanpa sesi ---------------------------------------------------------------


@pytest.mark.parametrize("actor", ["operator_tanpa_desa", "pimpinan"])
def test_role_denied_on_read(w: World, as_user, actor: str) -> None:
    client = as_user(getattr(w.users, actor))
    for path, params in _list_requests(w):
        response = client.get(path, params=params)
        assert response.status_code == 403, path
        assert response.json() == {"error": {"code": "ACCESS_DENIED", "message": ROLE_MESSAGE}}
        assert OWNER_A not in response.text


def test_no_session_on_read(w: World, as_user) -> None:
    client = as_user(None)
    for path, params in _list_requests(w):
        response = client.get(path, params=params)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_staff_reads_all_villages(w: World, as_user) -> None:
    client = as_user(w.users.staf)
    assert _ids(client.get("/api/businesses")) == {
        str(w.businesses.a.id),
        str(w.businesses.a_special.id),
        str(w.businesses.b.id),
    }
    assert _ids(client.get("/api/businesses", params={"q": NIK_A})) == {
        str(w.businesses.a_special.id)
    }
    assert _ids(client.get("/api/businesses", params={"village_code": VILLAGE_B})) == {
        str(w.businesses.b.id)
    }
    assert client.get(f"/api/businesses/{w.businesses.a_special.id}").status_code == 200


# --- Bentuk respons --------------------------------------------------------------------------


def test_list_item_omits_identity_and_shows_simulation(w: World, as_user) -> None:
    body = as_user(w.users.operator_a).get("/api/businesses", params={"q": NIK_A}).json()
    assert body["page"] == 1 and body["page_size"] == 20 and body["total"] == 1
    item = body["items"][0]
    assert set(item) == {
        "id", "business_name", "owner_name", "business_type_raw", "district_name",
        "village_name", "operational_status", "revision", "last_verified_at", "standardization",
    }
    assert item["standardization"] == {
        "status": "SIMULASI", "label": "Simulasi — belum distandardisasi",
    }


def test_detail_fields(w: World, as_user) -> None:
    body = as_user(w.users.staf).get(f"/api/businesses/{w.businesses.a_special.id}").json()
    assert body["data_origin"] == "ISIAN_FORMULIR"
    assert body["data_origin_label"] == "Isian formulir"
    assert body["district_name"] == "Kecamatan Uji Satu" and body["village_name"] == "Desa Uji A"
    assert body["verified_by"] is None and body["revision"] == 1
    assert body["standardization"]["status"] == "SIMULASI"
    for key in ("phone", "address", "nib", "marketing_channels", "capital_idr", "created_at"):
        assert key in body


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
def test_invalid_paging_rejected(w: World, as_user, params: dict) -> None:
    response = as_user(w.users.operator_a).get("/api/businesses", params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_paging(w: World, as_user) -> None:
    client = as_user(w.users.staf)
    first = client.get("/api/businesses", params={"page_size": 2}).json()
    second = client.get("/api/businesses", params={"page_size": 2, "page": 2}).json()
    assert first["total"] == second["total"] == 3
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    assert {i["id"] for i in first["items"]}.isdisjoint({i["id"] for i in second["items"]})


# --- Log penolakan (FR-029a) -----------------------------------------------------------------


def test_each_denial_logs_one_line_without_personal_data(
    w: World, as_user, app_caplog: AppLogCapture
) -> None:
    detail_a = f"/api/businesses/{w.businesses.a_special.id}"
    cases = [
        (as_user(w.users.operator_b), detail_a, {}, "reason=desa_lain"),
        (as_user(w.users.operator_b), f"/api/businesses/{uuid.uuid4()}", {}, "reason=tidak_ada"),
        (as_user(w.users.pimpinan), "/api/businesses", {"q": OWNER_A}, "reason=peran"),
        (as_user(w.users.operator_tanpa_desa), detail_a, {}, "reason=operator_tanpa_desa"),
        (as_user(None), "/api/businesses", {"q": NIK_A}, "reason=tanpa_sesi"),
    ]
    for client, path, params, reason in cases:
        app_caplog.clear()
        client.get(path, params=params)
        lines = access_denied_lines(app_caplog)
        assert len(lines) == 1, (path, lines)
        line = lines[0]
        assert reason in line and "method=GET" in line
        assert "route=/api/businesses" in line
        for leaked in (OWNER_A, NIK_A, "Penanda", str(w.businesses.a_special.id), "q="):
            assert leaked not in app_caplog.text

    # Operator desa B yang mencari nama desa A tidak ditolak (hasil kosong), tidak ada data di log.
    app_caplog.clear()
    as_user(w.users.operator_b).get("/api/businesses", params={"q": OWNER_A})
    assert access_denied_lines(app_caplog) == []
    assert OWNER_A not in app_caplog.text


def test_denial_log_carries_user_id(
    w: World, as_user, app_caplog: AppLogCapture
) -> None:
    client = as_user(w.users.operator_b)
    app_caplog.clear()
    client.get(f"/api/businesses/{w.businesses.a_special.id}")
    (line,) = access_denied_lines(app_caplog)
    assert f"user_id={w.users.operator_b.id}" in line
