"""Alur impor staf dari unggah sampai konfirmasi (SC-001, US1-1–US1-8; contracts 002 §3.1; T032).

Hanya berkas sintetis dari `tests/fixtures/xlsx_builder.py`. Deteksi duplikat (US3) aktif, tetapi
dunia uji ini tidak memuat kembaran seed usaha:02, jadi baris 16 memakai `status_tanpa_duplikat`;
baris lain memakai `status` lengkap (baris 14, 15, 18 = kandidat duplikat dalam berkas).
"""

import hashlib
import uuid

import pytest
from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.imports import ImportBatch, ImportRow, ImportSourceFile
from app.models.revisions import BusinessRevision
from tests.conftest import DISTRICT_2, VILLAGE_A, VILLAGE_B, upload_import
from tests.fixtures import xlsx_builder as builder

MIXED, KEY = builder.build_mixed()
NO_TWIN_ROW = "16"  # kandidat terhadap usaha:02 seed; tidak ada di import_world
EXPECTED_STATUS = {
    n: r["status_tanpa_duplikat"] if n == NO_TWIN_ROW else r["status"]
    for n, r in KEY["rows"].items()
}
DUPLICATE_ROWS = [14, 15, 18]


def _expected_summary() -> dict[str, int]:
    names = {"VALID": "valid", "VALID_DENGAN_TEMUAN": "valid_with_findings",
             "BERMASALAH": "problem", "DIKECUALIKAN": "excluded"}
    summary = dict.fromkeys(names.values(), 0)
    for status in EXPECTED_STATUS.values():
        summary[names[status]] += 1
    summary["skipped_blank"] = KEY["summary"]["skipped_blank"]
    return summary


@pytest.fixture
def staff(import_world, as_user):
    return as_user(import_world.users.staf)


def _preview(staff, batch_id: str, mapping: dict | None = None):
    return staff.put(
        f"/api/imports/{batch_id}/preview",
        json={"sheet_name": "Data", "header_row": KEY["header_row"],
              "mapping": mapping if mapping is not None else KEY["mapping"]},
    )


def _uploaded(staff) -> str:
    response = upload_import(staff, MIXED)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _rows(staff, batch_id: str, **params) -> dict:
    response = staff.get(f"/api/imports/{batch_id}/rows", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _patch(staff, batch_id: str, row: int, body: dict):
    return staff.patch(f"/api/imports/{batch_id}/rows/{row}", json=body)


def test_upload_creates_batch_and_audit(staff, import_world) -> None:
    response = upload_import(staff, MIXED, file_name="Data UMKM contoh.xlsx")
    assert response.status_code == 201, response.text
    batch = response.json()
    assert batch["status"] == "UNGGAHAN"
    assert batch["file_name"] == "Data UMKM contoh.xlsx"
    assert batch["file_sha256"] == hashlib.sha256(MIXED).hexdigest()
    assert batch["file_size"] == len(MIXED)
    assert [(s["name"], s["hidden"], s["row_count"]) for s in batch["sheets"]] == [
        ("Data", False, 22), ("Arsip", True, 3)
    ]
    assert all(s["previously_imported"] is None for s in batch["sheets"])
    assert batch["uploaded_by"]["display_name"] == import_world.users.staf.display_name

    db = import_world.session
    stored = db.get(ImportSourceFile, uuid.UUID(batch["id"]))
    assert stored.content == MIXED and stored.sha256 == batch["file_sha256"]
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.import_batch_id == uuid.UUID(batch["id"]))
    ).all()
    assert [e.action for e in events] == ["IMPORT_UPLOADED"]
    # Nama berkas tidak pernah masuk audit.
    assert "Data UMKM" not in str(events[0].changes)

    detail = staff.get(f"/api/imports/{batch['id']}").json()
    assert [e["action"] for e in detail["events"]] == ["IMPORT_UPLOADED"]
    listing = staff.get("/api/imports").json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == batch["id"]
    assert "sheets" not in listing["items"][0] and "mapping" not in listing["items"][0]


def test_rejected_file_reason(staff) -> None:
    data, reason = builder.build_rejects()["bukan_zip"]
    response = upload_import(staff, data)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "FILE_REJECTED" and error["reason"] == reason


def test_file_too_large(staff) -> None:
    response = upload_import(staff, b"\0" * (10 * 1024 * 1024 + 1))
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_header_suggests_mapping(staff) -> None:
    batch_id = _uploaded(staff)
    response = staff.post(f"/api/imports/{batch_id}/header",
                          json={"sheet_name": "Data", "header_row": KEY["header_row"]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["suggested_mapping"] == KEY["mapping"]
    assert body["unmapped_duplicates"] == []
    assert body["columns"][11] == {"key": "L", "header": None, "label": "Kolom tanpa nama (L)"}
    assert body["reimport"] is None
    unknown = staff.post(f"/api/imports/{batch_id}/header",
                         json={"sheet_name": "Tidak Ada", "header_row": 1})
    assert unknown.status_code == 422


def test_preview_requires_village_and_district(staff) -> None:
    batch_id = _uploaded(staff)
    mapping = {k: v for k, v in KEY["mapping"].items() if k not in ("village", "district")}
    response = _preview(staff, batch_id, mapping)
    assert response.status_code == 422
    fields = {f["field"] for f in response.json()["error"]["fields"]}
    assert fields == {"mapping.village", "mapping.district"}


def test_full_flow_to_commit(staff, import_world) -> None:
    db = import_world.session
    batch_id = _uploaded(staff)

    preview = _preview(staff, batch_id)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["status"] == "PRATINJAU" and body["stale_corrections"] == 0
    assert body["summary"] == _expected_summary()
    assert body["capital_rule_version"] == "modal-v1"
    assert body["synonyms_version"] == "contoh-2026-12"
    state = staff.get(f"/api/imports/{batch_id}/preview").json()
    assert state["batch"]["summary"] == body["summary"] and state["stale_corrections"] == 0

    expected_problem = sorted(
        int(n) for n, status in EXPECTED_STATUS.items() if status == "BERMASALAH"
    )
    problem = _rows(staff, batch_id, status="BERMASALAH")
    assert [r["row_number"] for r in problem["items"]] == expected_problem
    assert problem["total"] == len(expected_problem)
    row6 = next(r for r in problem["items"] if r["row_number"] == 6)
    assert row6["source"]["E"] == {"t": "s", "v": builder.DESA_B}
    assert {f["code"]: f["message"] for f in row6["findings"]}["WILAYAH_TIDAK_COCOK"] == (
        "Desa tidak berada di kecamatan yang tertulis."
    )
    both = _rows(staff, batch_id, status=["VALID", "VALID_DENGAN_TEMUAN"], page_size=5)
    assert both["total"] == 19 - len(expected_problem) and len(both["items"]) == 5

    # Konfirmasi dengan baris bermasalah ditolak dengan daftar nomor baris.
    blocked = staff.post(f"/api/imports/{batch_id}/commit", json={},
                         headers={"Idempotency-Key": str(uuid.uuid4())})
    assert blocked.status_code == 409
    error = blocked.json()["error"]
    assert error["code"] == "ROWS_UNRESOLVED"
    assert error["row_numbers"] == expected_problem and error["total"] == len(expected_problem)

    # Baris 6: desa B dipilih untuk semua baris dengan pasangan sumber sama (hanya baris 6).
    fixed = _patch(staff, batch_id, 6, {"action": "PILIH_DESA", "village_code": VILLAGE_B,
                                        "apply_to_same_source": True})
    assert fixed.status_code == 200, fixed.text
    assert [r["row_number"] for r in fixed.json()["rows"]] == [6]
    assert fixed.json()["rows"][0]["status"] == "VALID_DENGAN_TEMUAN"
    assert fixed.json()["rows"][0]["mapped"]["district_code"] == DISTRICT_2
    # Baris 7 (desa tak dikenal) dan modal ambigu: pilih desa lalu isi modal.
    assert _patch(staff, batch_id, 7, {"action": "PILIH_DESA",
                                       "village_code": VILLAGE_A}).status_code == 200
    filled = _patch(staff, batch_id, 7, {"action": "ISI_MODAL", "capital_idr": 3_000_000})
    assert filled.json()["rows"][0]["status"] == "VALID_DENGAN_TEMUAN"
    # Modal negatif, bukan angka, rumus tanpa nilai, ambigu: impor dengan modal kosong.
    for row in (8, 9, 12, 20, 22):
        response = _patch(staff, batch_id, row, {"action": "MODAL_KOSONG"})
        assert response.status_code == 200, (row, response.text)
    # Nama + jenis kosong dan baris subtotal: kecualikan; satu dibatalkan lalu dikecualikan lagi.
    for row in (11, 23):
        assert _patch(staff, batch_id, row, {"action": "KECUALIKAN"}).status_code == 200
    # Kandidat duplikat dalam berkas: impor sebagai usaha terpisah (US3; tanpa penggabungan).
    for row in DUPLICATE_ROWS:
        response = _patch(staff, batch_id, row, {"action": "DUPLIKAT_IMPOR_TERPISAH",
                                                 "reason": "USAHA_BERBEDA_MENURUT_SUMBER"})
        assert response.status_code == 200, (row, response.text)
    undone = _patch(staff, batch_id, 11, {"action": "BATAL_KECUALIKAN"})
    assert undone.json()["rows"][0]["status"] == "BERMASALAH"
    summary = _patch(staff, batch_id, 11, {"action": "KECUALIKAN"}).json()["summary"]
    assert summary["problem"] == 0 and summary["excluded"] == 2

    # Nilai sumber tidak berubah oleh koreksi.
    row7 = db.scalar(select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id),
                                             ImportRow.row_number == 7))
    db.refresh(row7)
    assert row7.source_cells["I"] == {"t": "s", "v": "sekitar 3 juta"}
    assert row7.corrections[-1]["by"] == str(import_world.users.staf.id)

    committed = staff.post(f"/api/imports/{batch_id}/commit", json={},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert committed.status_code == 200, committed.text
    result = committed.json()
    assert result["status"] == "DIKONFIRMASI"
    assert result["created_count"] == 17 and result["committed_by"]["display_name"]

    db.expire_all()
    imported = db.scalars(select(Business).where(Business.data_origin == "IMPOR")).all()
    assert len(imported) == 17
    rows = {r.id: r for r in db.scalars(
        select(ImportRow).where(ImportRow.batch_id == uuid.UUID(batch_id))
    )}
    for business in imported:
        row = rows[business.import_row_id]
        assert row.business_id == business.id
        assert str(business.import_batch_id) == batch_id
        assert business.last_verified_at is None and business.verified_by is None
        assert business.revision == 1 and business.created_by == import_world.users.staf.id
        assert business.operational_status == "AKTIF"
        revisions = db.scalars(
            select(BusinessRevision).where(BusinessRevision.business_id == business.id)
        ).all()
        assert [(r.revision, r.created_by) for r in revisions] == [
            (1, import_world.users.staf.id)
        ]
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.business_id == business.id)
            .order_by(AuditEvent.id)
        ).all()
        expected_events = [("BUSINESS_CREATED", "IMPOR_DATA")]
        if row.row_number in DUPLICATE_ROWS:
            # Baris yang dilanjutkan sebagai usaha terpisah mencatat keputusan staf (R10, KT-108).
            expected_events.append(("DUPLICATE_CONTINUED", "USAHA_BERBEDA_MENURUT_SUMBER"))
        assert [(e.action, e.reason) for e in events] == expected_events

    by_row = {rows[b.import_row_id].row_number: b for b in imported}
    four = by_row[4]
    identity = db.get(BusinessIdentity, four.id)
    assert identity.nik == "0999010101900101" and identity.owner_name_key
    assert four.capital_idr == 2_500_000 and four.capital_origin == "IMPOR_ANGKA_SUMBER"
    assert four.import_incomplete is False and four.has_nib is True
    assert four.business_type_key == "tenunulos"
    # NIK angka Excel tidak dipindahkan → atribut wajib kosong → belum lengkap.
    five = by_row[5]
    assert db.get(BusinessIdentity, five.id).nik is None
    assert five.import_incomplete is True
    assert five.capital_origin == "IMPOR_NORMALISASI" and five.capital_source_text == "Rp 1.500.000"
    assert by_row[7].capital_origin == "IMPOR_KOREKSI_STAF"
    assert by_row[8].capital_origin == "IMPOR_DIKOSONGKAN_STAF" and by_row[8].capital_idr is None
    assert by_row[21].capital_origin == "IMPOR_KOSONG_SUMBER"
    assert by_row[6].village_code == VILLAGE_B and by_row[6].district_code == DISTRICT_2
    assert 11 not in by_row and 23 not in by_row

    batch_events = db.scalars(
        select(AuditEvent).where(AuditEvent.import_batch_id == uuid.UUID(batch_id))
        .order_by(AuditEvent.id)
    ).all()
    assert [e.action for e in batch_events] == ["IMPORT_UPLOADED", "IMPORT_COMMITTED"]
    counts = {c["field"]: c["count"] for c in batch_events[1].changes}
    assert counts == {"rows_imported": 17, "rows_excluded": 2,
                      "rows_with_findings": counts["rows_with_findings"], "rows_problem": 0}
    assert set(batch_events[1].changes[0]) == {"field", "count"}

    stored = db.get(ImportBatch, uuid.UUID(batch_id))
    assert stored.status == "DIKONFIRMASI" and stored.committed_at is not None

    # Koreksi atau pratinjau ulang pada batch terkonfirmasi → 409.
    late = _patch(staff, batch_id, 4, {"action": "KECUALIKAN"})
    assert late.status_code == 409 and late.json()["error"]["code"] == "BATCH_STATE_CONFLICT"
    assert _preview(staff, batch_id).json()["error"]["code"] == "BATCH_STATE_CONFLICT"


def test_bulk_village_correction_same_source(staff, import_world) -> None:
    """`apply_to_same_source` memperbaiki semua baris dengan pasangan desa/kecamatan sumber sama."""
    data = builder.build_hundred()
    response = upload_import(staff, data, file_name="impor_002_seratus.xlsx")
    batch_id = response.json()["id"]
    mapping = {"no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E",
               "district": "F", "business_type": "G", "nib": "H", "capital": "I", "phone": "J",
               "note": "K"}
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": 1, "mapping": mapping})
    assert built.status_code == 200, built.text
    assert built.json()["summary"]["problem"] == len(builder.HUNDRED_PROBLEM_ROWS)
    fixed = _patch(staff, batch_id, 51, {"action": "PILIH_DESA", "village_code": VILLAGE_A,
                                         "apply_to_same_source": True})
    assert [r["row_number"] for r in fixed.json()["rows"]] == [51]


def test_row_action_validation(staff) -> None:
    batch_id = _uploaded(staff)
    # Sebelum pratinjau dibangun, koreksi ditolak.
    early = _patch(staff, batch_id, 4, {"action": "KECUALIKAN"})
    assert early.status_code == 409 and early.json()["error"]["code"] == "BATCH_STATE_CONFLICT"
    _preview(staff, batch_id)
    assert _patch(staff, batch_id, 4, {"action": "ISI_MODAL", "capital_idr": -5}).status_code == 422
    assert _patch(staff, batch_id, 4, {"action": "HAPUS"}).status_code == 422
    assert _patch(staff, batch_id, 4, {"action": "PILIH_DESA",
                                       "village_code": "00.00.00.0000"}).status_code == 422
    assert _patch(staff, batch_id, 999, {"action": "KECUALIKAN"}).status_code == 404


def test_mapping_change_keeps_and_marks_corrections(staff) -> None:
    batch_id = _uploaded(staff)
    _preview(staff, batch_id)
    _patch(staff, batch_id, 7, {"action": "PILIH_DESA", "village_code": VILLAGE_A})
    _patch(staff, batch_id, 7, {"action": "ISI_MODAL", "capital_idr": 3_000_000})
    mapping = {k: v for k, v in KEY["mapping"].items() if k != "capital"}
    rebuilt = _preview(staff, batch_id, mapping)
    assert rebuilt.status_code == 200
    assert rebuilt.json()["stale_corrections"] == 1
    assert rebuilt.json()["cancelled_corrections"] == 0
    row7 = next(r for r in _rows(staff, batch_id, page_size=100)["items"] if r["row_number"] == 7)
    assert [c["stale"] for c in row7["corrections"]] == [False, True]
    assert [c["cancelled"] for c in row7["corrections"]] == [False, False]
    assert row7["mapped"]["village_code"] == VILLAGE_A


def _row(staff, batch_id: str, number: int) -> dict:
    return next(r for r in _rows(staff, batch_id, page_size=100)["items"]
                if r["row_number"] == number)


def test_moved_mapping_cancels_corrections(staff) -> None:
    """KT-87 (revisi): kolom modal dipindah → koreksi modal dibatalkan, koreksi desa tetap."""
    batch_id = _uploaded(staff)
    _preview(staff, batch_id)
    _patch(staff, batch_id, 7, {"action": "PILIH_DESA", "village_code": VILLAGE_A})
    _patch(staff, batch_id, 7, {"action": "ISI_MODAL", "capital_idr": 3_000_000})
    _patch(staff, batch_id, 8, {"action": "MODAL_KOSONG"})
    assert _row(staff, batch_id, 7)["corrections"][1]["columns"] == {"capital": "I"}

    moved = {**KEY["mapping"], "capital": "L"}
    rebuilt = _preview(staff, batch_id, moved)
    assert rebuilt.status_code == 200, rebuilt.text
    body = rebuilt.json()
    assert body["cancelled_corrections"] == 2 and body["stale_corrections"] == 0
    row7 = _row(staff, batch_id, 7)
    assert [c["cancelled"] for c in row7["corrections"]] == [False, True]
    assert row7["corrections"][1]["cancelled_reason"] == "PEMETAAN_DIPINDAH"
    assert row7["mapped"]["village_code"] == VILLAGE_A
    assert row7["mapped"]["capital_origin"] != "IMPOR_KOREKSI_STAF"
    assert "MODAL_DIKOREKSI" not in {f["code"] for f in row7["findings"]}
    row8 = _row(staff, batch_id, 8)
    assert row8["mapped"]["capital_origin"] != "IMPOR_DIKOSONGKAN_STAF"

    # Kembali ke kolom semula: koreksi tetap batal dan tidak dihitung dua kali.
    back = _preview(staff, batch_id, KEY["mapping"]).json()
    assert back["cancelled_corrections"] == 0
    assert _row(staff, batch_id, 7)["corrections"][1]["cancelled"] is True
    assert _row(staff, batch_id, 8)["status"] == "BERMASALAH"


def test_count_of_businesses_unchanged_before_commit(staff, import_world) -> None:
    batch_id = _uploaded(staff)
    _preview(staff, batch_id)
    db = import_world.session
    assert db.scalar(select(func.count()).select_from(Business)) == 2
