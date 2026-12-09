"""Kandidat duplikat pada impor dan keputusan staf per baris (SC-006, FR-017–FR-018, R10; T066).

Hanya berkas sintetis. Pasangan "data awal" baris 16 dibuat lewat API formulir operator dengan isi
yang sama dengan seed `usaha:02` (NIK, nama pengusaha, jenis usaha), sehingga kunci identitasnya
diisi oleh alur yang sama dengan seed.
"""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.duplicates import DuplicateReview
from app.models.identity import BusinessIdentity
from app.models.imports import ImportBatch, ImportRow
from tests.conftest import DISTRICT_1, VILLAGE_A, upload_import
from tests.fixtures import xlsx_builder as builder

MIXED, KEY = builder.build_mixed()
DUPLICATE_ROWS = [int(n) for n, r in KEY["rows"].items() if r["duplicate"]]


@pytest.fixture
def staff(import_world, as_user):
    return as_user(import_world.users.staf)


def _create_twin(client) -> str:
    """Usaha formulir di desa A yang sama dengan seed `usaha:02`."""
    body = {
        "district_code": DISTRICT_1, "village_code": VILLAGE_A,
        "owner_name": "Pengusaha Contoh 02", "nik": "0999010101900002",
        "phone": "080000000002", "address": "Jalan Contoh No. 2",
        "business_name": "Usaha Contoh Kopi 02", "business_type_raw": "kopi bubuk",
        "main_product_description": None, "years_operating": 3, "capital_idr": 5_000_000,
        "annual_sales_band": None, "has_nib": True, "nib": "0100000000002", "has_pirt": None,
        "has_halal": None, "marketing_channels": [], "training_history": [],
    }
    response = client.post("/api/businesses", json=body,
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def twin(import_world, as_user) -> str:
    return _create_twin(as_user(import_world.users.operator_a))


def _ready(staff) -> str:
    batch_id = upload_import(staff, MIXED).json()["id"]
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": KEY["header_row"],
                            "mapping": KEY["mapping"]})
    assert built.status_code == 200, built.text
    return batch_id


def _rows(staff, batch_id: str, **params) -> dict[int, dict]:
    page = staff.get(f"/api/imports/{batch_id}/rows", params={"page_size": 100, **params}).json()
    return {r["row_number"]: r for r in page["items"]}


def _patch(staff, batch_id: str, row: int, body: dict):
    return staff.patch(f"/api/imports/{batch_id}/rows/{row}", json=body)


def _commit(staff, batch_id: str):
    return staff.post(f"/api/imports/{batch_id}/commit", json={},
                      headers={"Idempotency-Key": str(uuid.uuid4())})


def test_candidates_are_problems_until_decided(staff, twin) -> None:
    batch_id = _ready(staff)
    assert staff.get(f"/api/imports/{batch_id}").json()["summary"] == KEY["summary"]
    rows = _rows(staff, batch_id)
    for number in DUPLICATE_ROWS:
        assert rows[number]["status"] == "BERMASALAH", number
        assert "DUPLIKAT_BELUM_DIPUTUSKAN" in {f["code"] for f in rows[number]["findings"]}
    assert rows[14]["duplicate_matches"] == [{"kind": "BARIS", "ref": 4, "reasons": ["NIK_SAMA"]}]
    assert rows[15]["duplicate_matches"] == [
        {"kind": "BARIS", "ref": 4, "reasons": ["NAMA_JENIS_SAMA"]}
    ]
    assert rows[16]["duplicate_matches"] == [
        {"kind": "USAHA", "ref": twin, "reasons": ["NIK_SAMA", "NAMA_JENIS_SAMA"]}
    ]
    assert rows[4]["duplicate_matches"] == []

    decided = _patch(staff, batch_id, 14, {"action": "DUPLIKAT_IMPOR_TERPISAH",
                                           "reason": "USAHA_BERBEDA_MENURUT_SUMBER"})
    assert decided.status_code == 200, decided.text
    row = decided.json()["rows"][0]
    assert row["status"] == "VALID_DENGAN_TEMUAN"
    assert row["duplicate_decision"] == "IMPOR_TERPISAH"
    assert "DUPLIKAT_DIIMPOR_TERPISAH" in {f["code"] for f in row["findings"]}

    # Mengecualikan baris 4 menghapus kandidat baris 15 (baris dikecualikan tidak ikut).
    assert _patch(staff, batch_id, 4, {"action": "KECUALIKAN"}).status_code == 200
    rows = _rows(staff, batch_id)
    assert rows[15]["duplicate_matches"] == []
    assert rows[15]["status"] == "VALID_DENGAN_TEMUAN"


def test_invalid_duplicate_decisions(staff, twin) -> None:
    batch_id = _ready(staff)
    assert _patch(staff, batch_id, 14, {"action": "DUPLIKAT_IMPOR_TERPISAH"}).status_code == 422
    assert _patch(staff, batch_id, 14, {"action": "DUPLIKAT_IMPOR_TERPISAH",
                                        "reason": "ALASAN_LAIN"}).status_code == 422
    # Baris tanpa kandidat tidak dapat diberi keputusan duplikat.
    assert _patch(staff, batch_id, 4, {"action": "DUPLIKAT_KECUALIKAN"}).status_code == 422
    assert _rows(staff, batch_id)[14]["duplicate_decision"] is None


def _snapshot(db) -> dict:
    db.expire_all()
    return {
        b.id: (b.revision, b.updated_at, b.capital_idr, b.village_code)
        for b in db.scalars(select(Business))
    }


def test_commit_records_import_reviews(staff, twin, import_world) -> None:
    db = import_world.session
    batch_id = _ready(staff)
    decisions = {
        14: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "USAHA_BERBEDA_MENURUT_SUMBER"},
        15: {"action": "DUPLIKAT_KECUALIKAN"},
        16: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "PERLU_PENINJAUAN_STAF"},
        18: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "USAHA_BERBEDA_MENURUT_SUMBER"},
    }
    for number, body in decisions.items():
        assert _patch(staff, batch_id, number, body).status_code == 200, number
    for number in _rows(staff, batch_id, status="BERMASALAH"):
        assert number not in decisions
        assert _patch(staff, batch_id, number, {"action": "KECUALIKAN"}).status_code == 200
    excluded15 = _rows(staff, batch_id)[15]
    assert excluded15["status"] == "DIKECUALIKAN"
    assert excluded15["duplicate_decision"] == "KECUALIKAN"

    before = _snapshot(db)
    committed = _commit(staff, batch_id)
    assert committed.status_code == 200, committed.text

    after = _snapshot(db)
    assert {k: after[k] for k in before} == before  # usaha lama tidak berubah
    assert len(after) == len(before) + committed.json()["created_count"]

    rows = {r.row_number: r for r in db.scalars(
        select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id)))}
    reviews = db.scalars(select(DuplicateReview).where(DuplicateReview.source == "IMPOR")).all()
    by_business = {r.business_id: r for r in reviews}
    assert len(reviews) == 3
    for review in reviews:
        assert review.decision == "LANJUT" and review.staff_status == "BELUM_DITINJAU"
        assert review.staff_status_version == 0 and review.explanation is None
        assert review.business_revision == 1
    pair14 = by_business[rows[14].business_id]
    assert pair14.candidate_business_id == rows[4].business_id
    assert pair14.import_row_id == rows[14].id
    assert pair14.match_reasons == ["NIK_SAMA"]
    assert pair14.continue_reason == "USAHA_BERBEDA_MENURUT_SUMBER"
    pair16 = by_business[rows[16].business_id]
    assert str(pair16.candidate_business_id) == twin
    assert pair16.match_reasons == ["NIK_SAMA", "NAMA_JENIS_SAMA"]
    assert pair16.continue_reason == "PERLU_PENINJAUAN_STAF"
    assert by_business[rows[18].business_id].candidate_business_id == rows[17].business_id
    assert rows[15].business_id is None

    events = db.scalars(select(AuditEvent).where(
        AuditEvent.action == "DUPLICATE_CONTINUED",
        AuditEvent.business_id.in_([r.business_id for r in reviews]),
    )).all()
    assert sorted((str(e.business_id), e.reason) for e in events) == sorted(
        (str(r.business_id), r.continue_reason) for r in reviews
    )
    assert all(e.changes == [] for e in events)
    # Identitas tidak tergabung: setiap usaha impor punya identitasnya sendiri.
    assert db.scalar(select(func.count()).select_from(BusinessIdentity)) == len(after)


def test_new_form_business_after_preview_blocks_commit(staff, import_world, as_user) -> None:
    db = import_world.session
    batch_id = _ready(staff)
    rows = _rows(staff, batch_id)
    assert rows[16]["duplicate_matches"] == []
    for number in (14, 15, 18):
        _patch(staff, batch_id, number, {"action": "DUPLIKAT_KECUALIKAN"})
    for number in _rows(staff, batch_id, status="BERMASALAH"):
        _patch(staff, batch_id, number, {"action": "KECUALIKAN"})

    twin = _create_twin(as_user(import_world.users.operator_a))
    before = _snapshot(db)
    blocked = _commit(staff, batch_id)
    assert blocked.status_code == 409
    error = blocked.json()["error"]
    assert error["code"] == "DUPLICATE_REVIEW_REQUIRED"
    assert error["row_numbers"] == [16] and error["total"] == 1
    assert _snapshot(db) == before
    db.expire_all()
    assert db.get(ImportBatch, uuid.UUID(batch_id)).status == "PRATINJAU"

    # Pratinjau dibangun ulang: kandidat baru tampil dan harus diputuskan.
    staff.put(f"/api/imports/{batch_id}/preview",
              json={"sheet_name": "Data", "header_row": KEY["header_row"],
                    "mapping": KEY["mapping"]})
    row16 = _rows(staff, batch_id)[16]
    assert row16["status"] == "BERMASALAH"
    assert row16["duplicate_matches"][0]["ref"] == twin
