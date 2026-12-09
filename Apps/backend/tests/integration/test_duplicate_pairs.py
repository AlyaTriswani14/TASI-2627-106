"""Antrean pasangan duplikat dan penandaan staf (FR-019, R11, contracts 002 §3.3; T067).

Pasangan `FORMULIR` dibuat lewat alur operator fitur 001 (NIK sama + penjelasan); pasangan `IMPOR`
lewat konfirmasi fixture sintetis campuran dengan keputusan "impor sebagai usaha terpisah".
"""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.duplicates import DuplicateReview, DuplicateStaffMarking
from app.models.identity import BusinessIdentity
from tests.conftest import DISTRICT_2, VILLAGE_A, VILLAGE_B, upload_import
from tests.fixtures import xlsx_builder as builder
from tests.integration.test_businesses import create

MIXED, KEY = builder.build_mixed()
SECRET = "Penjelasan rahasia operator 0999015555555555"


@pytest.fixture
def pairs(import_world, as_user) -> dict:
    """Satu pasangan FORMULIR (desa A) dan dua pasangan IMPOR (baris 14 desa A, baris 18 desa B)."""
    operator = as_user(import_world.users.operator_a)
    form = create(operator, nik="0999010101900001", owner_name="Pengusaha Lanjut",
                  business_name="Usaha Lanjut",
                  duplicate_ack={"candidate_ids": [str(import_world.businesses.a.id)],
                                 "explanation": SECRET})
    assert form.status_code == 201, form.text

    staff = as_user(import_world.users.staf)
    batch_id = upload_import(staff, MIXED).json()["id"]
    assert staff.put(f"/api/imports/{batch_id}/preview",
                     json={"sheet_name": "Data", "header_row": KEY["header_row"],
                           "mapping": KEY["mapping"]}).status_code == 200
    base = f"/api/imports/{batch_id}/rows"
    for number, body in {
        14: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "USAHA_BERBEDA_MENURUT_SUMBER"},
        15: {"action": "DUPLIKAT_KECUALIKAN"},
        18: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "PERLU_PENINJAUAN_STAF"},
    }.items():
        assert staff.patch(f"{base}/{number}", json=body).status_code == 200, number
    problems = staff.get(base, params={"status": "BERMASALAH", "page_size": 100}).json()["items"]
    for row in problems:
        staff.patch(f"{base}/{row['row_number']}", json={"action": "KECUALIKAN"})
    committed = staff.post(f"/api/imports/{batch_id}/commit", json={},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert committed.status_code == 200, committed.text

    db = import_world.session
    db.expire_all()
    reviews = db.scalars(select(DuplicateReview)).all()
    form_review = next(r for r in reviews if r.source == "FORMULIR")
    return {"staff": staff, "form": form_review.id,
            "imports": [r.id for r in reviews if r.source == "IMPOR"]}


def _list(staff, **params) -> dict:
    response = staff.get("/api/duplicate-pairs", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _mark(staff, pair_id, body: dict, key: str | None = None):
    headers = {"Idempotency-Key": key} if key != "" else {}
    if key is None:
        headers["Idempotency-Key"] = str(uuid.uuid4())
    return staff.post(f"/api/duplicate-pairs/{pair_id}/markings", json=body, headers=headers)


def test_queue_lists_form_and_import_pairs_with_filters(pairs) -> None:
    staff = pairs["staff"]
    everything = _list(staff)
    assert everything["total"] == 3
    item = next(i for i in everything["items"] if i["id"] == str(pairs["form"]))
    assert item["source"] == "FORMULIR" and item["match_reasons"] == ["NIK_SAMA"]
    assert item["staff_status"] == "BELUM_DITINJAU" and item["staff_status_version"] == 0
    assert item["staff_status_label"]
    assert item["village"]["code"] == VILLAGE_A and item["village"]["name"]
    assert set(item["business"]) == {"id", "owner_name", "business_name", "business_type_raw",
                                     "data_origin"}
    assert item["candidate"]["data_origin"] == "ISIAN_FORMULIR"
    assert item["created_at"]

    assert _list(staff, source="IMPOR")["total"] == 2
    assert _list(staff, source="FORMULIR")["total"] == 1
    assert _list(staff, district_code=DISTRICT_2)["total"] == 1
    assert _list(staff, village_code=VILLAGE_B)["items"][0]["source"] == "IMPOR"
    assert _list(staff, village_code=VILLAGE_A)["total"] == 2
    assert _list(staff, staff_status="USAHA_SAMA")["total"] == 0
    paged = _list(staff, page_size=2)
    assert paged["total"] == 3 and len(paged["items"]) == 2
    assert staff.get("/api/duplicate-pairs", params={"source": "LAIN"}).status_code == 422


def test_detail_hides_operator_explanation(pairs) -> None:
    staff = pairs["staff"]
    response = staff.get(f"/api/duplicate-pairs/{pairs['form']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert SECRET not in response.text and "0999015555555555" not in response.text
    assert body["decision"] == "LANJUT" and body["continue_reason"] is None
    assert body["has_operator_explanation"] is True
    assert body["markings"] == []
    imported = staff.get(f"/api/duplicate-pairs/{pairs['imports'][0]}").json()
    assert imported["continue_reason"] in ("USAHA_BERBEDA_MENURUT_SUMBER", "PERLU_PENINJAUAN_STAF")
    assert imported["continue_reason_label"]
    assert imported["has_operator_explanation"] is False
    assert staff.get(f"/api/duplicate-pairs/{uuid.uuid4()}").status_code == 404


def _business_state(db, ids) -> list:
    db.expire_all()
    out = []
    for business_id in ids:
        business = db.get(Business, business_id)
        identity = db.get(BusinessIdentity, business_id)
        out.append((business.revision, business.updated_at, business.village_code,
                    identity.nik, identity.owner_name))
    return out


def test_marking_versions_reasons_idempotency_and_audit(pairs, import_world) -> None:
    db = import_world.session
    staff, pair_id = pairs["staff"], pairs["form"]
    review = db.get(DuplicateReview, pair_id)
    ids = [review.business_id, review.candidate_business_id]
    before = _business_state(db, ids)

    body = {"status": "USAHA_BERBEDA", "reason": "PEMILIK_ATAU_JENIS_BERBEDA",
            "expected_version": 0}
    key = str(uuid.uuid4())
    first = _mark(staff, pair_id, body, key)
    assert first.status_code == 200, first.text
    marked = first.json()
    assert marked["staff_status"] == "USAHA_BERBEDA" and marked["staff_status_version"] == 1
    assert [(m["version"], m["status"], m["reason"]) for m in marked["markings"]] == [
        (1, "USAHA_BERBEDA", "PEMILIK_ATAU_JENIS_BERBEDA")
    ]
    assert marked["markings"][0]["decided_by"]["display_name"]
    assert marked["markings"][0]["reason_label"]

    # Kunci yang sama → hasil semula tanpa penandaan baru; isi berbeda → 422.
    again = _mark(staff, pair_id, body, key)
    assert again.status_code == 200 and again.json() == marked
    reused = _mark(staff, pair_id, {**body, "reason": "KONFIRMASI_LAPANGAN"}, key)
    assert reused.status_code == 422
    assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert _mark(staff, pair_id, body, "").status_code == 422

    stale = _mark(staff, pair_id, {**body, "status": "BELUM_PASTI",
                                   "reason": "INFORMASI_BELUM_CUKUP"})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"

    mismatched = _mark(staff, pair_id, {"status": "USAHA_SAMA", "reason": "INFORMASI_BELUM_CUKUP",
                                        "expected_version": 1})
    assert mismatched.status_code == 422
    assert "reason" in {f["field"] for f in mismatched.json()["error"]["fields"]}

    second = _mark(staff, pair_id, {"status": "USAHA_SAMA", "reason": "KONFIRMASI_LAPANGAN",
                                    "expected_version": 1})
    assert second.status_code == 200 and second.json()["staff_status_version"] == 2
    assert _list(staff, staff_status="USAHA_SAMA")["total"] == 1

    db.expire_all()
    markings = db.scalars(select(DuplicateStaffMarking).where(
        DuplicateStaffMarking.duplicate_review_id == pair_id).order_by(
        DuplicateStaffMarking.version)).all()
    assert [(m.version, m.status) for m in markings] == [(1, "USAHA_BERBEDA"), (2, "USAHA_SAMA")]
    events = db.scalars(select(AuditEvent).where(
        AuditEvent.duplicate_review_id == pair_id).order_by(AuditEvent.id)).all()
    assert [(e.action, e.reason, e.changes) for e in events] == [
        ("DUPLICATE_PAIR_MARKED", "PEMILIK_ATAU_JENIS_BERBEDA",
         [{"field": "staff_status", "old": "BELUM_DITINJAU", "new": "USAHA_BERBEDA"}]),
        ("DUPLICATE_PAIR_MARKED", "KONFIRMASI_LAPANGAN",
         [{"field": "staff_status", "old": "USAHA_BERBEDA", "new": "USAHA_SAMA"}]),
    ]
    assert _business_state(db, ids) == before
    # Keputusan awal operator tidak berubah.
    review = db.get(DuplicateReview, pair_id)
    assert review.decision == "LANJUT" and review.explanation == SECRET
    assert db.scalar(select(func.count()).select_from(DuplicateReview)) == 3
