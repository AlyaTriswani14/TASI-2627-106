"""Akses `/api/imports/**` hanya untuk staf dinas (FR-029, contracts 002 §4; T035).

Fase 5 (T068) menambah jalur `/api/duplicate-pairs/**` (contracts 002 §3.3); nilai sumber usaha
diuji di `test_import_snapshot.py`. Fase 8 (T098, US6) melengkapi sisa baris matriks §4 dengan batch
terkonfirmasi berisi usaha desa A, A2, dan B: `import-source`, daftar dan detail usaha, rute baca
lain usaha impor, serta `scale-preview`/`scale-rule`. Uji ini lulus sejak ditulis karena pemeriksaan
peran sudah dibangun pada Fase 3–7; daya tangkapnya diperiksa dengan uji mutasi sementara (KT-120).
"""

import uuid

import pytest

from tests.conftest import access_denied_lines, upload_import
from tests.fixtures import xlsx_builder as builder

DATA = builder.build_rows(3)
DENIED_ROLES = ("operator_a", "operator_b", "operator_tanpa_desa", "pimpinan")


def _routes(batch_id: str) -> list[tuple[str, str, dict]]:
    return [
        ("POST", "/api/imports", {"content": DATA, "headers": {
            "Content-Type": "application/octet-stream", "X-Nama-Berkas": "a.xlsx",
            "Idempotency-Key": str(uuid.uuid4())}}),
        ("GET", "/api/imports", {}),
        ("GET", f"/api/imports/{batch_id}", {}),
        ("POST", f"/api/imports/{batch_id}/header", {"json": {"sheet_name": "Data",
                                                              "header_row": 1}}),
        ("PUT", f"/api/imports/{batch_id}/preview", {"json": {"sheet_name": "Data",
                                                              "header_row": 1, "mapping": {}}}),
        ("GET", f"/api/imports/{batch_id}/preview", {}),
        ("GET", f"/api/imports/{batch_id}/rows", {}),
        ("PATCH", f"/api/imports/{batch_id}/rows/2", {"json": {"action": "KECUALIKAN"}}),
        ("POST", f"/api/imports/{batch_id}/commit", {
            "json": {}, "headers": {"Idempotency-Key": str(uuid.uuid4())}}),
        # Fase 4 (US2): pembatalan dan unduh berkas sumber.
        ("DELETE", f"/api/imports/{batch_id}", {}),
        ("GET", f"/api/imports/{batch_id}/source-file", {}),
    ]


@pytest.fixture
def batch_id(import_world, as_user) -> str:
    staff = as_user(import_world.users.staf)
    response = upload_import(staff, DATA)
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.parametrize("role", DENIED_ROLES)
def test_non_staff_denied_everywhere_identically(
    role, import_world, as_user, batch_id, app_caplog
) -> None:
    client = as_user(getattr(import_world.users, role))
    guessed = str(uuid.uuid4())
    for existing, missing in zip(_routes(batch_id), _routes(guessed), strict=True):
        method, path, kwargs = existing
        real = client.request(method, path, **kwargs)
        fake = client.request(missing[0], missing[1], **missing[2])
        assert real.status_code == 403, (method, path, real.text)
        assert real.json() == fake.json(), (method, path)
        assert real.json()["error"]["code"] == "ACCESS_DENIED"
        assert batch_id not in real.text
    lines = access_denied_lines(app_caplog)
    assert len(lines) == 2 * len(_routes(batch_id))
    assert all(batch_id not in line for line in lines)


def test_without_session_401(import_world, as_user, batch_id) -> None:
    client = as_user(None)
    for method, path, kwargs in _routes(batch_id):
        response = client.request(method, path, **kwargs)
        assert response.status_code == 401, (method, path)


def test_role_checked_before_body(import_world, as_user, batch_id) -> None:
    """Isi tidak valid tetap 403 untuk non-staf (sesi → peran → objek → validasi)."""
    client = as_user(import_world.users.operator_a)
    response = client.put(f"/api/imports/{batch_id}/preview", json={"tidak": "sah"})
    assert response.status_code == 403
    huge = client.post("/api/imports", content=b"\0" * (11 * 1024 * 1024),
                       headers={"Content-Type": "application/octet-stream",
                                "X-Nama-Berkas": "a.xlsx", "Idempotency-Key": str(uuid.uuid4())})
    assert huge.status_code == 403


def test_staff_gets_404_for_unknown_batch(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    assert staff.get(f"/api/imports/{uuid.uuid4()}").status_code == 404


# --- Pasangan duplikat (T068; contracts 002 §3.3) -------------------------------------------------


def _pair_routes(pair_id: str) -> list[tuple[str, str, dict]]:
    return [
        ("GET", "/api/duplicate-pairs", {}),
        ("GET", f"/api/duplicate-pairs/{pair_id}", {}),
        ("POST", f"/api/duplicate-pairs/{pair_id}/markings", {
            "json": {"status": "BELUM_PASTI", "reason": "INFORMASI_BELUM_CUKUP",
                     "expected_version": 0},
            "headers": {"Idempotency-Key": str(uuid.uuid4())}}),
    ]


@pytest.fixture
def pair_id(import_world, as_user) -> str:
    from sqlalchemy import select

    from app.models.duplicates import DuplicateReview
    from tests.integration.test_businesses import create

    operator = as_user(import_world.users.operator_a)
    response = create(operator, nik="0999010101900001", owner_name="Pengusaha Lanjut",
                      business_name="Usaha Lanjut",
                      duplicate_ack={"candidate_ids": [str(import_world.businesses.a.id)],
                                     "explanation": "Usaha berbeda (uji sintetis)."})
    assert response.status_code == 201, response.text
    import_world.session.expire_all()
    return str(import_world.session.scalar(select(DuplicateReview.id)))


@pytest.mark.parametrize("role", DENIED_ROLES)
def test_duplicate_pairs_denied_for_non_staff(role, import_world, as_user, pair_id) -> None:
    client = as_user(getattr(import_world.users, role))
    guessed = str(uuid.uuid4())
    for existing, missing in zip(_pair_routes(pair_id), _pair_routes(guessed), strict=True):
        real = client.request(existing[0], existing[1], **existing[2])
        fake = client.request(missing[0], missing[1], **missing[2])
        assert real.status_code == 403, (existing[0], existing[1], real.text)
        assert real.json() == fake.json()
        assert pair_id not in real.text


def test_duplicate_pairs_without_session_401(import_world, as_user, pair_id) -> None:
    client = as_user(None)
    for method, path, kwargs in _pair_routes(pair_id):
        assert client.request(method, path, **kwargs).status_code == 401, (method, path)


# --- Sisa matriks contracts §4 (T098, US6) -----------------------------------------------

PLAIN_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}
SECRET_FILE = "berkas_rahasia_uji.xlsx"
STAFF_ONLY_KEYS = ("batch_id", "sheet_name", "file_name", "imported_by")
NO_VILLAGE_OR_LEADER = ("operator_tanpa_desa", "pimpinan")
SCALE_PATHS = ("/api/reference/scale-rule", "/api/scale-preview?capital_idr=1000000")


@pytest.fixture
def committed(import_world, as_user) -> dict:
    """Batch terkonfirmasi: tiga usaha impor (desa A, A2, B) dari berkas sintetis."""
    from sqlalchemy import select

    from app.models.businesses import Business
    from app.models.imports import ImportRow

    staff = as_user(import_world.users.staf)
    batch_id = upload_import(staff, builder.build_rows(3), file_name=SECRET_FILE).json()["id"]
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": 1, "mapping": PLAIN_MAPPING})
    assert built.status_code == 200, built.text
    done = staff.post(f"/api/imports/{batch_id}/commit", json={},
                      headers={"Idempotency-Key": str(uuid.uuid4())})
    assert done.status_code == 200, done.text
    db = import_world.session
    db.expire_all()
    by_village = {}
    for row in db.scalars(select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id))):
        business = db.get(Business, row.business_id)
        by_village[business.village_code] = str(business.id)
    return {"batch_id": batch_id, "staff": staff, "by_village": by_village}


def _imported_a(import_world, committed) -> str:
    return committed["by_village"][import_world.businesses.a.village_code]


def _imported_b(import_world, committed) -> str:
    return committed["by_village"][import_world.businesses.b.village_code]


@pytest.mark.parametrize("role", DENIED_ROLES)
def test_import_source_denied_for_non_staff(
    role, import_world, as_user, committed, app_caplog
) -> None:
    client = as_user(getattr(import_world.users, role))
    business_id = _imported_a(import_world, committed)
    real = client.get(f"/api/businesses/{business_id}/import-source")
    fake = client.get(f"/api/businesses/{uuid.uuid4()}/import-source")
    assert real.status_code == fake.status_code == 403
    assert real.json() == fake.json()
    assert real.json()["error"]["code"] == "ACCESS_DENIED"
    assert committed["batch_id"] not in real.text and SECRET_FILE not in real.text
    lines = access_denied_lines(app_caplog)
    assert len(lines) == 2
    assert all(business_id not in line and SECRET_FILE not in line for line in lines)


def test_import_source_staff_200_and_no_session_401(import_world, as_user, committed) -> None:
    path = f"/api/businesses/{_imported_a(import_world, committed)}/import-source"
    assert committed["staff"].get(path).status_code == 200
    assert as_user(None).get(path).status_code == 401


def test_list_operator_sees_only_own_village_imports(import_world, as_user, committed) -> None:
    for user, own, other in (
        (import_world.users.operator_a, _imported_a(import_world, committed),
         _imported_b(import_world, committed)),
        (import_world.users.operator_b, _imported_b(import_world, committed),
         _imported_a(import_world, committed)),
    ):
        response = as_user(user).get("/api/businesses", params={"data_origin": "IMPOR"})
        assert response.status_code == 200
        ids = {item["id"] for item in response.json()["items"]}
        assert ids == {own}, (user.username, ids)
        assert other not in response.text
        assert committed["batch_id"] not in response.text and SECRET_FILE not in response.text
    staff = committed["staff"].get("/api/businesses", params={"data_origin": "IMPOR"}).json()
    assert {i["id"] for i in staff["items"]} == set(committed["by_village"].values())


@pytest.mark.parametrize("role", NO_VILLAGE_OR_LEADER)
def test_list_and_detail_denied_without_village_or_leader(
    role, import_world, as_user, committed, app_caplog
) -> None:
    client = as_user(getattr(import_world.users, role))
    listing = client.get("/api/businesses")
    detail = client.get(f"/api/businesses/{_imported_a(import_world, committed)}")
    for response in (listing, detail):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "ACCESS_DENIED"
        assert SECRET_FILE not in response.text
    assert len(access_denied_lines(app_caplog)) == 2


def test_list_and_detail_without_session_401(import_world, as_user, committed) -> None:
    client = as_user(None)
    assert client.get("/api/businesses").status_code == 401
    assert client.get(f"/api/businesses/{_imported_a(import_world, committed)}").status_code == 401


def test_detail_operator_a_without_source_or_batch(import_world, as_user, committed) -> None:
    response = as_user(import_world.users.operator_a).get(
        f"/api/businesses/{_imported_a(import_world, committed)}")
    assert response.status_code == 200
    body = response.json()
    assert body["data_origin"] == "IMPOR"
    for key in STAFF_ONLY_KEYS:
        assert key not in body["import"], key
    assert body.get("capital_source_text") is None
    assert committed["batch_id"] not in response.text and SECRET_FILE not in response.text


def test_detail_operator_b_gets_identical_404(import_world, as_user, committed, app_caplog) -> None:
    client = as_user(import_world.users.operator_b)
    real = client.get(f"/api/businesses/{_imported_a(import_world, committed)}")
    fake = client.get(f"/api/businesses/{uuid.uuid4()}")
    assert real.status_code == fake.status_code == 404
    assert real.json() == fake.json()
    assert SECRET_FILE not in real.text


def test_detail_staff_200_with_batch_details(import_world, committed) -> None:
    body = committed["staff"].get(f"/api/businesses/{_imported_a(import_world, committed)}").json()
    assert body["import"]["batch_id"] == committed["batch_id"]
    assert body["import"]["file_name"] == SECRET_FILE


@pytest.mark.parametrize("role", ("operator_a", "operator_b", "staf"))
def test_scale_routes_allowed(role, import_world, as_user) -> None:
    client = as_user(getattr(import_world.users, role))
    for path in SCALE_PATHS:
        assert client.get(path).status_code == 200, (role, path)


@pytest.mark.parametrize("role", NO_VILLAGE_OR_LEADER)
def test_scale_routes_denied(role, import_world, as_user, app_caplog) -> None:
    client = as_user(getattr(import_world.users, role))
    for path in SCALE_PATHS:
        response = client.get(path)
        assert response.status_code == 403, (role, path)
        assert response.json()["error"]["code"] == "ACCESS_DENIED"
    assert len(access_denied_lines(app_caplog)) == len(SCALE_PATHS)


def test_scale_routes_without_session_401(import_world, as_user) -> None:
    client = as_user(None)
    for path in SCALE_PATHS:
        assert client.get(path).status_code == 401, path


def test_other_read_routes_on_imported_business(import_world, as_user, committed) -> None:
    """Audit T099: `audit-events` dan `duplicate-checks` usaha impor mengikuti batas desa dan tidak
    membawa rincian batch untuk operator."""
    business_id = _imported_a(import_world, committed)
    operator_a = as_user(import_world.users.operator_a)
    operator_b = as_user(import_world.users.operator_b)
    for suffix in ("audit-events", "duplicate-checks"):
        own = operator_a.get(f"/api/businesses/{business_id}/{suffix}")
        assert own.status_code == 200, (suffix, own.text)
        assert committed["batch_id"] not in own.text and SECRET_FILE not in own.text
        other = operator_b.get(f"/api/businesses/{business_id}/{suffix}")
        fake = operator_b.get(f"/api/businesses/{uuid.uuid4()}/{suffix}")
        assert other.status_code == fake.status_code == 404
        assert other.json() == fake.json()
        for role in NO_VILLAGE_OR_LEADER:
            denied = as_user(getattr(import_world.users, role)).get(
                f"/api/businesses/{business_id}/{suffix}")
            assert denied.status_code == 403, (role, suffix)
