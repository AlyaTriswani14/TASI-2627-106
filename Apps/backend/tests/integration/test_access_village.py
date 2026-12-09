"""Matriks akses desa (contracts/api.md §4, research R6, FR-002–FR-005, FR-029a).

Baris baca dari T036; baris PUT, ubah status, dan POST dengan desa lain dari T051. Baris
audit-events, duplicate-checks, dan draf ditambahkan sebelum endpointnya dibuat (T065, T073, T081).
"""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.drafts import FormDraft
from app.models.revisions import BusinessRevision
from tests.conftest import (
    DISTRICT_1,
    DISTRICT_2,
    VILLAGE_A,
    VILLAGE_A2,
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
        (f"/api/businesses/{w.businesses.a_special.id}/audit-events", {}),
        (f"/api/businesses/{w.businesses.a_special.id}/duplicate-checks", {}),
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


def test_operator_b_audit_events_of_village_a_identical_to_missing(w: World, as_user) -> None:
    client = as_user(w.users.operator_b)
    other_village = client.get(f"/api/businesses/{w.businesses.a_special.id}/audit-events")
    missing = client.get(f"/api/businesses/{uuid.uuid4()}/audit-events")

    for response in (other_village, missing):
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    assert other_village.content == missing.content
    assert other_village.headers["content-type"] == missing.headers["content-type"]
    assert other_village.headers["content-length"] == missing.headers["content-length"]
    assert OWNER_A not in other_village.text and NIK_A not in other_village.text


def test_operator_b_duplicate_checks_of_village_a_identical_to_missing(
    w: World, as_user
) -> None:
    client = as_user(w.users.operator_b)
    other_village = client.get(f"/api/businesses/{w.businesses.a_special.id}/duplicate-checks")
    missing = client.get(f"/api/businesses/{uuid.uuid4()}/duplicate-checks")

    for response in (other_village, missing):
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    assert other_village.content == missing.content
    assert other_village.headers["content-type"] == missing.headers["content-type"]
    assert other_village.headers["content-length"] == missing.headers["content-length"]
    assert OWNER_A not in other_village.text and NIK_A not in other_village.text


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
    assert (
        client.get(f"/api/businesses/{w.businesses.a_special.id}/audit-events").status_code == 200
    )
    assert (
        client.get(f"/api/businesses/{w.businesses.a_special.id}/duplicate-checks").status_code
        == 200
    )


# --- Bentuk respons --------------------------------------------------------------------------


def test_list_item_omits_identity_and_shows_simulation(w: World, as_user) -> None:
    body = as_user(w.users.operator_a).get("/api/businesses", params={"q": NIK_A}).json()
    assert body["page"] == 1 and body["page_size"] == 20 and body["total"] == 1
    item = body["items"][0]
    # Fitur 002 (contracts 002 §3.2) menambah asal data, tanda impor belum lengkap, dan skala
    # per kriteria (Fase 7; tanpa skala tunggal).
    assert set(item) == {
        "id", "business_name", "owner_name", "business_type_raw", "district_name",
        "village_name", "operational_status", "revision", "last_verified_at", "standardization",
        "data_origin", "data_origin_label", "import_incomplete", "scale",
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


# --- Baris tulis (T051): PUT, ubah status, POST dengan desa lain -----------------------------


def _key() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _business_body(village_code: str = VILLAGE_A, district_code: str = DISTRICT_1) -> dict:
    return {
        "district_code": district_code,
        "village_code": village_code,
        "owner_name": "Pengusaha Pengganti",
        "nik": "0999010101900088",
        "phone": None,
        "address": None,
        "business_name": "Usaha Pengganti",
        "business_type_raw": "jenis usaha uji",
        "main_product_description": None,
        "years_operating": None,
        "capital_idr": 5_000_000,
        "annual_sales_band": None,
        "has_nib": None,
        "nib": None,
        "has_pirt": None,
        "has_halal": None,
        "marketing_channels": [],
        "training_history": [],
    }


def _write_requests(business_id) -> list[tuple[str, str, dict]]:
    return [
        ("PUT", f"/api/businesses/{business_id}", _business_body() | {"revision": 1}),
        (
            "POST",
            f"/api/businesses/{business_id}/status",
            {"operational_status": "BERHENTI", "reason": "KOREKSI_STATUS", "revision": 1},
        ),
    ]


def _assert_record_a_unchanged(w: World) -> None:
    w.session.expire_all()
    business = w.session.get(Business, w.businesses.a_special.id)
    assert business.revision == 1 and business.operational_status == "AKTIF"
    assert business.business_name == BUSINESS_A
    assert w.session.scalar(select(func.count()).select_from(BusinessRevision)) == 0


def test_operator_b_write_on_village_a_identical_to_missing(w: World, as_user) -> None:
    client = as_user(w.users.operator_b)
    for (method, path, body), (_, missing_path, _) in zip(
        _write_requests(w.businesses.a_special.id), _write_requests(uuid.uuid4()), strict=True
    ):
        other_village = client.request(method, path, json=body, headers=_key())
        missing = client.request(method, missing_path, json=body, headers=_key())
        assert other_village.status_code == 404, path
        assert other_village.json() == NOT_FOUND
        assert other_village.content == missing.content
    _assert_record_a_unchanged(w)


def test_operator_b_object_check_precedes_validation(w: World, as_user) -> None:
    """Isi tidak valid tetap 404: cakupan desa diperiksa sebelum validasi (contracts §3.4)."""
    client = as_user(w.users.operator_b)
    for method, path, _body in _write_requests(w.businesses.a_special.id):
        response = client.request(method, path, json={"nik": "salah"})
        assert response.status_code == 404, path
        assert response.json() == NOT_FOUND


@pytest.mark.parametrize("actor", ["operator_tanpa_desa", "staf", "pimpinan"])
def test_role_denied_on_write(w: World, as_user, actor: str) -> None:
    client = as_user(getattr(w.users, actor))
    requests = _write_requests(w.businesses.a_special.id) + [
        ("POST", "/api/businesses", _business_body()),
    ]
    for method, path, body in requests:
        response = client.request(method, path, json=body, headers=_key())
        assert response.status_code == 403, (actor, path)
        assert response.json() == {"error": {"code": "ACCESS_DENIED", "message": ROLE_MESSAGE}}
    _assert_record_a_unchanged(w)


def test_no_session_on_write(w: World, as_user) -> None:
    client = as_user(None)
    requests = _write_requests(w.businesses.a_special.id) + [
        ("POST", "/api/businesses", _business_body()),
    ]
    for method, path, body in requests:
        response = client.request(method, path, json=body, headers=_key())
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    _assert_record_a_unchanged(w)


@pytest.mark.parametrize("village", [VILLAGE_A, VILLAGE_A2])
def test_operator_b_create_in_other_village_rejected(w: World, as_user, village: str) -> None:
    response = as_user(w.users.operator_b).post(
        "/api/businesses", json=_business_body(village_code=village), headers=_key()
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {f["field"] for f in error["fields"]} == {"village_code"}
    w.session.expire_all()
    assert w.session.scalar(select(func.count()).select_from(Business)) == 3


def test_operator_b_writes_own_village(w: World, as_user) -> None:
    """Kontrol positif: penolakan di atas bukan karena endpoint tidak berfungsi."""
    client = as_user(w.users.operator_b)
    created = client.post(
        "/api/businesses",
        json=_business_body(village_code=VILLAGE_B, district_code=DISTRICT_2),
        headers=_key(),
    )
    assert created.status_code == 201, created.text
    put = client.put(
        f"/api/businesses/{w.businesses.b.id}",
        json=_business_body(village_code=VILLAGE_B, district_code=DISTRICT_2)
        | {
            "revision": 1,
            "nik": "0999020101900099",
            "owner_name": "Pengusaha Diperbarui B",
            "business_name": "Usaha Diperbarui B",
        },
        headers=_key(),
    )
    assert put.status_code == 200, put.text


# --- Baris draf (T081; contracts §4) ---------------------------------------------------------


def _create_draft_a(w: World, as_user) -> str:
    resp = as_user(w.users.operator_a).post(
        "/api/drafts",
        json={
            "values": {
                "district_code": DISTRICT_1,
                "village_code": VILLAGE_A,
                "owner_name": OWNER_A,
                "nik": NIK_A,
                "business_name": BUSINESS_A,
                "business_type_raw": "tenun",
                "capital_idr": "1000000",
            }
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_draft_access_matrix_cross_village_roles_and_session(w: World, as_user) -> None:
    draft_id = _create_draft_a(w, as_user)

    # Operator desa B atas draf operator A -> 404 identik UUID acak; daftar draf tidak memuatnya.
    op_b = as_user(w.users.operator_b)
    assert op_b.get("/api/drafts").json()["items"] == []
    for method, body in (
        ("GET", None),
        ("PUT", {"values": {"business_name": "X"}, "revision": 1}),
        ("DELETE", None),
    ):
        other = op_b.request(method, f"/api/drafts/{draft_id}", json=body)
        missing = op_b.request(method, f"/api/drafts/{uuid.uuid4()}", json=body)
        assert other.status_code == 404
        assert other.content == missing.content

    # POST/PUT bisnis oleh operator B memakai draft_id milik operator A (record/isi desa B) -> 404.
    post_b = op_b.post(
        "/api/businesses",
        json=_business_body(village_code=VILLAGE_B, district_code=DISTRICT_2)
        | {"draft_id": draft_id},
        headers=_key(),
    )
    put_b = op_b.put(
        f"/api/businesses/{w.businesses.b.id}",
        json=_business_body(village_code=VILLAGE_B, district_code=DISTRICT_2)
        | {"revision": 1, "draft_id": draft_id},
        headers=_key(),
    )
    assert post_b.status_code == 404 and put_b.status_code == 404

    # Operator tanpa desa, staf, pimpinan -> 403 pada semua endpoint draf dan POST/PUT draft_id.
    for actor in ("operator_tanpa_desa", "staf", "pimpinan"):
        client = as_user(getattr(w.users, actor))
        assert client.get("/api/drafts").status_code == 403
        assert (
            client.post("/api/drafts", json={"values": {"business_name": "X"}}).status_code == 403
        )
        assert client.get(f"/api/drafts/{draft_id}").status_code == 403
        assert (
            client.put(f"/api/drafts/{draft_id}", json={"values": {}, "revision": 1}).status_code
            == 403
        )
        assert client.delete(f"/api/drafts/{draft_id}").status_code == 403

    # Tanpa sesi -> 401.
    anon = as_user(None)
    assert anon.get("/api/drafts").status_code == 401
    assert anon.post("/api/drafts", json={"values": {}}).status_code == 401
    assert anon.get(f"/api/drafts/{draft_id}").status_code == 401
    assert (
        anon.put(f"/api/drafts/{draft_id}", json={"values": {}, "revision": 1}).status_code == 401
    )
    assert anon.delete(f"/api/drafts/{draft_id}").status_code == 401

    # Draf A tetap utuh.
    assert as_user(w.users.operator_a).get(f"/api/drafts/{draft_id}").status_code == 200


def test_draft_owner_isolation_within_same_village(w: World, as_user) -> None:
    """Operator lain di desa yang sama (`operator_a2`) tetap mendapat 404 atas draf operator A."""
    draft_id = _create_draft_a(w, as_user)
    op_a2 = as_user(w.users.operator_a2)

    assert op_a2.get("/api/drafts").json()["items"] == []
    assert op_a2.get(f"/api/drafts/{draft_id}").status_code == 404
    assert (
        op_a2.put(
            f"/api/drafts/{draft_id}",
            json={"values": {"business_name": "Dibajak"}, "revision": 1},
        ).status_code
        == 404
    )
    assert op_a2.delete(f"/api/drafts/{draft_id}").status_code == 404

    # POST dan PUT dengan isi/record desa A milik pemohon memakai draft_id milik operator A -> 404.
    before_biz_count = w.session.scalar(select(func.count()).select_from(Business))
    before_rev_count = w.session.scalar(select(func.count()).select_from(BusinessRevision))
    before_audit_count = w.session.scalar(select(func.count()).select_from(AuditEvent))

    post_a2 = op_a2.post(
        "/api/businesses",
        json=_business_body(village_code=VILLAGE_A, district_code=DISTRICT_1)
        | {"draft_id": draft_id},
        headers=_key(),
    )
    put_a2 = op_a2.put(
        f"/api/businesses/{w.businesses.a.id}",
        json=_business_body(village_code=VILLAGE_A, district_code=DISTRICT_1)
        | {"revision": 1, "draft_id": draft_id},
        headers=_key(),
    )
    assert post_a2.status_code == 404
    assert put_a2.status_code == 404

    # POST draf dengan business_id desa lain -> 404.
    cross_biz_draft = op_a2.post(
        "/api/drafts",
        json={"business_id": str(w.businesses.b.id), "base_revision": 1, "values": {}},
    )
    assert cross_biz_draft.status_code == 404

    # Draf operator A tetap utuh dan tidak ada usaha/revisi/audit baru.
    w.session.expire_all()
    assert w.session.get(FormDraft, uuid.UUID(draft_id)) is not None
    assert w.session.scalar(select(func.count()).select_from(Business)) == before_biz_count
    assert w.session.scalar(select(func.count()).select_from(BusinessRevision)) == before_rev_count
    assert w.session.scalar(select(func.count()).select_from(AuditEvent)) == before_audit_count
