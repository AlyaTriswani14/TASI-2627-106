"""Asal nilai modal usaha hasil impor (FR-020–FR-022, US4-1–US4-6, R12; fitur 002 T080).

Hanya berkas sintetis dari `tests/fixtures/xlsx_builder.py` (fixture campuran). Baris yang dipakai:
4 = sel angka bulat, 6 = "2,5 jt", 7 = "sekitar 3 juta" dikoreksi staf, 8 = angka negatif yang
diimpor dengan modal kosong, 21 = "-" (kosong di sumber). Formulir fitur 001 tetap hanya menerima
bilangan bulat rupiah.
"""

import uuid

import pytest
from sqlalchemy import select

from app.models.businesses import Business
from app.models.imports import ImportRow
from tests.conftest import VILLAGE_A, VILLAGE_B, upload_import
from tests.fixtures import xlsx_builder as builder
from tests.integration.test_businesses import key, update_body

MIXED, KEY = builder.build_mixed()
DUPLICATE_ROWS = (14, 15, 18)

# baris → (capital_idr, capital_source_text, capital_origin)
EXPECTED = {
    6: (2_500_000, "2,5 jt", "IMPOR_NORMALISASI"),
    7: (3_000_000, "sekitar 3 juta", "IMPOR_KOREKSI_STAF"),
    8: (None, "-1", "IMPOR_DIKOSONGKAN_STAF"),
    4: (2_500_000, "2500000", "IMPOR_ANGKA_SUMBER"),
    21: (None, "-", "IMPOR_KOSONG_SUMBER"),
}


def _patch(client, batch_id: str, row: int, body: dict) -> None:
    response = client.patch(f"/api/imports/{batch_id}/rows/{row}", json=body)
    assert response.status_code == 200, (row, response.text)


def _findings(client, batch_id: str) -> dict[int, set[str]]:
    items = client.get(f"/api/imports/{batch_id}/rows", params={"page_size": 100}).json()["items"]
    return {r["row_number"]: {f["code"] for f in r["findings"]} for r in items}


@pytest.fixture
def committed(import_world, as_user):
    """Batch campuran dipratinjau, diselesaikan seperti alur staf, lalu dikonfirmasi."""
    staff = as_user(import_world.users.staf)
    uploaded = upload_import(staff, MIXED)
    assert uploaded.status_code == 201, uploaded.text
    batch_id = uploaded.json()["id"]
    preview = staff.put(f"/api/imports/{batch_id}/preview",
                        json={"sheet_name": "Data", "header_row": KEY["header_row"],
                              "mapping": KEY["mapping"]})
    assert preview.status_code == 200, preview.text
    findings = _findings(staff, batch_id)

    _patch(staff, batch_id, 6, {"action": "PILIH_DESA", "village_code": VILLAGE_B})
    _patch(staff, batch_id, 7, {"action": "PILIH_DESA", "village_code": VILLAGE_A})
    _patch(staff, batch_id, 7, {"action": "ISI_MODAL", "capital_idr": 3_000_000})
    for row in (8, 9, 12, 20, 22):
        _patch(staff, batch_id, row, {"action": "MODAL_KOSONG"})
    for row in (11, 23):
        _patch(staff, batch_id, row, {"action": "KECUALIKAN"})
    for row in DUPLICATE_ROWS:
        _patch(staff, batch_id, row, {"action": "DUPLIKAT_IMPOR_TERPISAH",
                                      "reason": "USAHA_BERBEDA_MENURUT_SUMBER"})
    done = staff.post(f"/api/imports/{batch_id}/commit", json={},
                      headers={"Idempotency-Key": str(uuid.uuid4())})
    assert done.status_code == 200, done.text

    db = import_world.session
    db.expire_all()
    rows = db.scalars(select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id))).all()
    by_row = {r.row_number: db.get(Business, r.business_id) for r in rows if r.business_id}
    return {"batch_id": batch_id, "findings": findings, "by_row": by_row}


def test_capital_provenance_per_origin(committed) -> None:
    by_row = committed["by_row"]
    for row, (amount, source_text, origin) in EXPECTED.items():
        business = by_row[row]
        assert (business.capital_idr, business.capital_source_text, business.capital_origin) == (
            amount, source_text, origin
        ), row
        assert business.capital_rule_version == "modal-v1", row


def test_every_imported_business_has_origin_and_short_source(committed) -> None:
    for row, business in committed["by_row"].items():
        assert business.capital_origin is not None, row
        assert business.capital_origin.startswith("IMPOR_"), row
        assert business.capital_rule_version == "modal-v1", row
        assert business.capital_source_text is None or len(business.capital_source_text) <= 100
    # Modal kosong tidak menjadi 0 (US4-5); modal 0 di sumber tetap 0 (baris 19).
    assert committed["by_row"][21].capital_idr is None
    assert committed["by_row"][8].capital_idr is None
    assert committed["by_row"][19].capital_idr == 0


def test_integer_cells_carry_no_normalization_finding(committed) -> None:
    findings = committed["findings"]
    for row in (4, 16, 19):  # sel angka bulat 2.500.000, 3.000.000, dan 0
        assert "MODAL_DINORMALISASI" not in findings[row], row
    for row in (5, 6, 14, 15, 17, 18):  # teks yang dinormalisasi
        assert "MODAL_DINORMALISASI" in findings[row], row


def _operator_detail(client, business: Business) -> dict:
    response = client.get(f"/api/businesses/{business.id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_form_rejects_text_capital_on_imported_business(import_world, as_user, committed) -> None:
    operator = as_user(import_world.users.operator_a)
    business = committed["by_row"][7]
    detail = _operator_detail(operator, business)
    response = operator.put(f"/api/businesses/{business.id}",
                            json=update_body(detail, capital_idr="2,5 jt"), headers=key())
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    import_world.session.expire_all()
    stored = import_world.session.get(Business, business.id)
    assert stored.capital_origin == "IMPOR_KOREKSI_STAF" and stored.revision == 1


def test_form_change_sets_isian_and_keeps_source_text(import_world, as_user, committed) -> None:
    operator = as_user(import_world.users.operator_a)
    business = committed["by_row"][7]
    detail = _operator_detail(operator, business)
    assert detail["capital_origin"] == "IMPOR_KOREKSI_STAF"
    assert detail["capital_source_text"] is None  # teks sumber hanya untuk staf

    response = operator.put(f"/api/businesses/{business.id}",
                            json=update_body(detail, capital_idr=4_000_000), headers=key())
    assert response.status_code == 200, response.text
    assert response.json()["capital_origin"] == "ISIAN"

    import_world.session.expire_all()
    stored = import_world.session.get(Business, business.id)
    assert stored.capital_idr == 4_000_000 and stored.capital_origin == "ISIAN"
    assert stored.capital_source_text == "sekitar 3 juta"
    assert stored.capital_rule_version == "modal-v1"

    staff = as_user(import_world.users.staf)
    staff_detail = staff.get(f"/api/businesses/{business.id}").json()
    assert staff_detail["capital_origin"] == "ISIAN"
    assert staff_detail["capital_source_text"] == "sekitar 3 juta"
