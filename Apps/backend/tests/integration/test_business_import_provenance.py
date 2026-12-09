"""Usaha hasil impor pada daftar dan detail usaha (contracts 002 §2 ImportProvenance, §3.2; T044).

Operator hanya menerima `imported_at`, `row_number`, `incomplete`, dan `findings`; rincian batch
(`batch_id`, `sheet_name`, `file_name`, `imported_by`) dan teks sumber modal hanya untuk staf.
Usaha impor tetap dibatasi desa lewat `load_business`/`scope_businesses`.
"""

import uuid

import pytest
from sqlalchemy import select

from app.models.businesses import Business
from app.models.imports import ImportRow
from tests.conftest import upload_import
from tests.fixtures import xlsx_builder as builder

PLAIN_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}
OPERATOR_IMPORT_KEYS = {"imported_at", "row_number", "incomplete", "findings"}
STAFF_ONLY_KEYS = {"batch_id", "sheet_name", "file_name", "imported_by"}


@pytest.fixture
def imported(import_world, as_user) -> dict:
    """Tiga baris sintetis (desa A2, B, A) diimpor oleh staf; baris 2 NIK dikosongkan."""
    staff = as_user(import_world.users.staf)
    uploaded = upload_import(staff, builder.build_rows(3), file_name="rahasia_berkas.xlsx")
    batch_id = uploaded.json()["id"]
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": 1, "mapping": PLAIN_MAPPING})
    assert built.status_code == 200, built.text
    committed = staff.post(f"/api/imports/{batch_id}/commit", json={},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert committed.status_code == 200, committed.text
    db = import_world.session
    rows = db.scalars(select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id))).all()
    by_village = {}
    for row in rows:
        by_village[db.get(Business, row.business_id).village_code] = row.business_id
    return {"batch_id": batch_id, "staff": staff, "by_village": by_village}


def test_list_shows_origin_and_filter(import_world, as_user, imported) -> None:
    operator_a = as_user(import_world.users.operator_a)
    items = operator_a.get("/api/businesses").json()["items"]
    origins = sorted((i["data_origin"], i["import_incomplete"]) for i in items)
    assert origins == [("IMPOR", False), ("ISIAN_FORMULIR", False)]
    only = operator_a.get("/api/businesses", params={"data_origin": "IMPOR"}).json()
    assert only["total"] == 1 and only["items"][0]["data_origin_label"] == "Impor"
    staff_all = imported["staff"].get("/api/businesses", params={"data_origin": "IMPOR"}).json()
    assert staff_all["total"] == 3
    assert operator_a.get("/api/businesses", params={"data_origin": "X"}).status_code == 422


def test_operator_detail_without_batch_details(import_world, as_user, imported) -> None:
    business_id = imported["by_village"][import_world.businesses.a.village_code]
    operator_a = as_user(import_world.users.operator_a)
    response = operator_a.get(f"/api/businesses/{business_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["data_origin"] == "IMPOR" and body["data_origin_label"] == "Impor"
    assert body["last_verified_at"] is None
    assert body["capital_origin"] == "IMPOR_ANGKA_SUMBER"
    assert body["capital_source_text"] is None
    assert set(body["import"]) == OPERATOR_IMPORT_KEYS
    assert body["import"]["row_number"] >= 2 and body["import"]["incomplete"] is False
    assert "rahasia_berkas" not in response.text and imported["batch_id"] not in response.text


def test_staff_detail_with_batch_details(import_world, imported) -> None:
    business_id = imported["by_village"][import_world.businesses.a.village_code]
    body = imported["staff"].get(f"/api/businesses/{business_id}").json()
    assert set(body["import"]) == OPERATOR_IMPORT_KEYS | STAFF_ONLY_KEYS
    assert body["import"]["batch_id"] == imported["batch_id"]
    assert body["import"]["sheet_name"] == "Data"
    assert body["import"]["file_name"] == "rahasia_berkas.xlsx"
    assert body["import"]["imported_by"]["display_name"] == import_world.users.staf.display_name
    assert body["capital_source_text"] is not None


def test_form_business_has_no_import(import_world, as_user, imported) -> None:
    operator_a = as_user(import_world.users.operator_a)
    body = operator_a.get(f"/api/businesses/{import_world.businesses.a.id}").json()
    assert body["import"] is None and body["data_origin"] == "ISIAN_FORMULIR"


def test_other_village_imported_business_404_identical(import_world, as_user, imported) -> None:
    business_id = imported["by_village"][import_world.businesses.a.village_code]
    operator_b = as_user(import_world.users.operator_b)
    real = operator_b.get(f"/api/businesses/{business_id}")
    fake = operator_b.get(f"/api/businesses/{uuid.uuid4()}")
    assert real.status_code == fake.status_code == 404
    assert real.json() == fake.json()
