"""Snapshot sumber tetap utuh setelah koreksi, konfirmasi, dan perubahan usaha (SC-004, FR-014;
T053). Hanya berkas sintetis dari `tests/fixtures/xlsx_builder.py`.
"""

import hashlib
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models.imports import ImportRow
from app.services.imports.xlsx_reader import data_rows, read_workbook
from tests.conftest import VILLAGE_A, upload_import
from tests.fixtures import xlsx_builder as builder

MIXED, KEY = builder.build_mixed()
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def confirmed(import_world, as_user) -> dict:
    """Fixture campuran dengan koreksi baris 7, sisa baris bermasalah dikecualikan, dikonfirmasi."""
    staff = as_user(import_world.users.staf)
    batch_id = upload_import(staff, MIXED).json()["id"]
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": KEY["header_row"],
                            "mapping": KEY["mapping"]})
    assert built.status_code == 200, built.text
    base = f"/api/imports/{batch_id}/rows"
    assert staff.patch(f"{base}/7", json={"action": "PILIH_DESA",
                                          "village_code": VILLAGE_A}).status_code == 200
    assert staff.patch(f"{base}/7", json={"action": "ISI_MODAL",
                                          "capital_idr": 3_000_000}).status_code == 200
    problems = staff.get(base, params={"status": "BERMASALAH", "page_size": 100}).json()["items"]
    for row in problems:
        assert staff.patch(f"{base}/{row['row_number']}",
                           json={"action": "KECUALIKAN"}).status_code == 200
    committed = staff.post(f"/api/imports/{batch_id}/commit", json={},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert committed.status_code == 200, committed.text
    db = import_world.session
    rows = {r.row_number: r for r in db.scalars(
        select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id)))}
    return {"batch_id": batch_id, "staff": staff, "rows": rows}


def _business_for_row(confirmed: dict, number: int) -> str:
    return str(confirmed["rows"][number].business_id)


def test_source_file_and_cells_unchanged_after_business_edit(
    import_world, as_user, confirmed
) -> None:
    staff, batch_id = confirmed["staff"], confirmed["batch_id"]
    # Operator desa A mengubah usaha hasil impor baris 4.
    operator = as_user(import_world.users.operator_a)
    business_id = _business_for_row(confirmed, 4)
    detail = operator.get(f"/api/businesses/{business_id}").json()
    body = {k: detail[k] for k in (
        "district_code", "village_code", "owner_name", "nik", "phone", "address",
        "business_name", "business_type_raw", "main_product_description", "years_operating",
        "capital_idr", "annual_sales_band", "has_nib", "nib", "has_pirt", "has_halal",
        "marketing_channels", "training_history",
    )}
    body.update(revision=detail["revision"], capital_idr=9_000_000,
                business_name="Usaha Contoh Diubah", owner_name="Pengusaha Contoh Diubah")
    updated = operator.put(f"/api/businesses/{business_id}", json=body,
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    if updated.status_code == 409:
        # Fixture memuat pasangan NIK sama antarbaris; operator melanjutkan dengan penjelasan
        # (alur fitur 001), karena deteksi duplikat impor (US3) belum dibangun.
        assert updated.json()["error"]["code"] == "DUPLICATE_REVIEW_REQUIRED"
        body["duplicate_ack"] = {
            "candidate_ids": [c["id"] for c in updated.json()["error"]["candidates"]],
            "explanation": "Usaha berbeda menurut operator (uji sintetis).",
        }
        updated = operator.put(f"/api/businesses/{business_id}", json=body,
                               headers={"Idempotency-Key": str(uuid.uuid4())})
    assert updated.status_code == 200, updated.text

    download = staff.get(f"/api/imports/{batch_id}/source-file")
    assert download.status_code == 200
    assert download.content == MIXED
    digest = hashlib.sha256(MIXED).hexdigest()
    assert download.headers["x-sha256"] == digest
    assert download.headers["cache-control"] == "no-store"
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["content-type"].startswith(XLSX_TYPE)

    expected = dict(data_rows(read_workbook(MIXED).sheet("Data"), KEY["header_row"])[0])
    db = import_world.session
    db.expire_all()
    stored = db.scalars(select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id))).all()
    assert {r.row_number: r.source_cells for r in stored} == expected

    # Nilai sumber baris 4 tetap, walau usaha sudah diubah operator.
    source = staff.get(f"/api/businesses/{business_id}/import-source")
    assert source.status_code == 200, source.text
    payload = source.json()
    assert payload["batch_id"] == batch_id and payload["sheet_name"] == "Data"
    assert payload["row_number"] == 4
    assert payload["source"] == expected[4]
    assert payload["mapping"] == KEY["mapping"]
    assert [c["key"] for c in payload["header_columns"]][:3] == ["A", "B", "C"]
    assert payload["corrections"] == []
    assert payload["capital_source_text"] == "2500000"


def test_corrections_kept_separately(import_world, confirmed) -> None:
    staff = confirmed["staff"]
    business_id = _business_for_row(confirmed, 7)
    payload = staff.get(f"/api/businesses/{business_id}/import-source").json()
    assert payload["source"]["I"] == {"t": "s", "v": "sekitar 3 juta"}
    corrections = payload["corrections"]
    assert [(c["field"], c["action"], c["value"]) for c in corrections] == [
        ("village", "PILIH_DESA", VILLAGE_A), ("capital", "ISI_MODAL", 3_000_000)
    ]
    for correction in corrections:
        assert correction["by"] == str(import_world.users.staf.id) and correction["at"]


def test_import_source_access(import_world, as_user, confirmed) -> None:
    business_id = _business_for_row(confirmed, 4)
    path = f"/api/businesses/{business_id}/import-source"
    assert as_user(import_world.users.operator_a).get(path).status_code == 403
    assert as_user(import_world.users.pimpinan).get(path).status_code == 403
    staff = confirmed["staff"]
    form = staff.get(f"/api/businesses/{import_world.businesses.a.id}/import-source")
    assert form.status_code == 404
    assert staff.get(f"/api/businesses/{uuid.uuid4()}/import-source").status_code == 404
    source_file = f"/api/imports/{confirmed['batch_id']}/source-file"
    assert as_user(import_world.users.operator_a).get(source_file).status_code == 403


def test_no_endpoint_changes_snapshot(import_world, confirmed) -> None:
    from app.main import app

    paths = app.openapi()["paths"]
    assert set(paths["/api/imports/{batch_id}/source-file"]) == {"get"}
    assert set(paths["/api/businesses/{business_id}/import-source"]) == {"get"}
    staff, batch_id = confirmed["staff"], confirmed["batch_id"]
    for method in ("put", "patch", "delete"):
        response = getattr(staff, method)(f"/api/imports/{batch_id}/source-file")
        assert response.status_code == 405, method
    # Batch terkonfirmasi tidak dapat dibatalkan.
    assert staff.delete(f"/api/imports/{batch_id}").status_code == 409


@pytest.mark.parametrize("statement", [
    "UPDATE import_source_files SET size = size WHERE batch_id = :id",
    "DELETE FROM import_source_files WHERE batch_id = :id",
    "UPDATE import_rows SET status = status WHERE batch_id = :id",
    "DELETE FROM import_rows WHERE batch_id = :id",
    "UPDATE import_batches SET summary = summary WHERE id = :id",
    "DELETE FROM import_batches WHERE id = :id",
])
def test_direct_sql_on_confirmed_batch_rejected(import_world, confirmed, statement) -> None:
    db = import_world.session
    with pytest.raises(DBAPIError):
        db.execute(text(statement), {"id": uuid.UUID(confirmed["batch_id"])})
        db.flush()
    db.rollback()
