"""Deteksi impor ulang berkas + sheet yang sama (SC-005, FR-015, R19, KT-80; T054).

Hanya berkas sintetis dari `tests/fixtures/xlsx_builder.py`. `build_rows` deterministik, sehingga
dua pembangunan menghasilkan SHA-256 yang sama.
"""

import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.imports import ImportBatch
from tests.conftest import TEST_PASSWORD, upload_import
from tests.fixtures import xlsx_builder as builder

PLAIN_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}
DATA = builder.build_rows(3)
MIXED, KEY = builder.build_mixed()


def _imports(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Business)
                     .where(Business.data_origin == "IMPOR"))


def _upload(client, data: bytes = DATA) -> dict:
    response = upload_import(client, data)
    assert response.status_code == 201, response.text
    return response.json()


def _preview(client, batch_id: str, *, ack: str | None = None, sheet: str = "Data",
             header_row: int = 1, mapping: dict | None = None):
    body = {"sheet_name": sheet, "header_row": header_row,
            "mapping": mapping or PLAIN_MAPPING}
    if ack is not None:
        body["reimport_ack"] = {"reason": ack}
    return client.put(f"/api/imports/{batch_id}/preview", json=body)


def _commit(client, batch_id: str):
    return client.post(f"/api/imports/{batch_id}/commit", json={},
                       headers={"Idempotency-Key": str(uuid.uuid4())})


def _continue_duplicates(client, batch_id: str) -> int:
    """Baris berkas yang sama cocok dengan usaha impor sebelumnya (R10, fitur 002 US3): staf
    melanjutkannya sebagai usaha terpisah dengan alasan wajib; tidak ada penggabungan otomatis."""
    rows = client.get(f"/api/imports/{batch_id}/rows",
                      params={"status": "BERMASALAH", "page_size": 100}).json()["items"]
    for row in rows:
        assert "DUPLIKAT_BELUM_DIPUTUSKAN" in {f["code"] for f in row["findings"]}
        decided = client.patch(f"/api/imports/{batch_id}/rows/{row['row_number']}",
                               json={"action": "DUPLIKAT_IMPOR_TERPISAH",
                                     "reason": "PERLU_PENINJAUAN_STAF"})
        assert decided.status_code == 200, decided.text
    return len(rows)


def _committed(client) -> dict:
    batch = _upload(client)
    assert _preview(client, batch["id"]).status_code == 200
    done = _commit(client, batch["id"])
    assert done.status_code == 200, done.text
    return done.json()


def test_reimport_detected_on_upload_header_and_preview(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    first = _committed(staff)

    second = _upload(staff)
    previous = second["sheets"][0]["previously_imported"]
    assert previous["id"] == first["id"]
    assert previous["created_count"] == 3
    assert previous["committed_by"]["display_name"] == import_world.users.staf.display_name
    assert previous["committed_at"]

    header = staff.post(f"/api/imports/{second['id']}/header",
                        json={"sheet_name": "Data", "header_row": 1}).json()
    assert header["reimport"]["id"] == first["id"]

    blocked = _preview(staff, second["id"])
    assert blocked.status_code == 409
    error = blocked.json()["error"]
    assert error["code"] == "REIMPORT_CONFIRMATION_REQUIRED"
    assert error["previous_batch"]["id"] == first["id"]
    assert error["previous_batch"]["created_count"] == 3
    assert error["previous_batch"]["committed_at"]
    assert error["previous_batch"]["committed_by"]["display_name"]
    # Penolakan tidak membangun pratinjau.
    assert staff.get(f"/api/imports/{second['id']}").json()["status"] == "UNGGAHAN"

    wrong = _preview(staff, second["id"], ack="ALASAN_LAIN")
    assert wrong.status_code == 422

    accepted = _preview(staff, second["id"], ack="DIMINTA_DINAS")
    assert accepted.status_code == 200, accepted.text
    body = accepted.json()
    assert body["previous_batch"]["id"] == first["id"]
    assert body["reimport_reason"] == "DIMINTA_DINAS"

    db = import_world.session
    db.expire_all()
    stored = db.get(ImportBatch, uuid.UUID(second["id"]))
    assert str(stored.previous_batch_id) == first["id"]
    assert stored.reimport_reason == "DIMINTA_DINAS"
    events = db.scalars(select(AuditEvent).where(
        AuditEvent.import_batch_id == stored.id).order_by(AuditEvent.id)).all()
    assert [(e.action, e.reason) for e in events] == [
        ("IMPORT_UPLOADED", None), ("IMPORT_REIMPORT_CONTINUED", "DIMINTA_DINAS")
    ]

    # Pratinjau ulang setelah disetujui tidak meminta lagi dan tidak mengaudit dua kali.
    assert _preview(staff, second["id"]).status_code == 200
    # Baris yang sama kini menjadi kandidat duplikat; konfirmasi menunggu keputusan staf.
    assert _commit(staff, second["id"]).json()["error"]["code"] == "ROWS_UNRESOLVED"
    assert _continue_duplicates(staff, second["id"]) == 3
    assert _commit(staff, second["id"]).status_code == 200
    assert _imports(db) == 6
    events = db.scalars(select(AuditEvent.action).where(
        AuditEvent.import_batch_id == stored.id)).all()
    assert events.count("IMPORT_REIMPORT_CONTINUED") == 1


def test_no_warning_for_other_sheet_other_file_or_unconfirmed(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    # Batch belum dikonfirmasi tidak memicu peringatan.
    pending = _upload(staff)
    assert _preview(staff, pending["id"]).status_code == 200
    again = _upload(staff)
    assert again["sheets"][0]["previously_imported"] is None
    # Batch dibatalkan tidak memicu peringatan.
    assert staff.delete(f"/api/imports/{pending['id']}").status_code == 204
    assert _upload(staff)["sheets"][0]["previously_imported"] is None

    # Berkas berbeda tidak memicu peringatan.
    _committed(staff)
    other = _upload(staff, builder.build_rows(4))
    assert other["sheets"][0]["previously_imported"] is None
    assert _preview(staff, other["id"]).status_code == 200

    # Sheet lain dari berkas yang sama tidak memicu peringatan.
    mixed = _upload(staff, MIXED)
    assert _preview(staff, mixed["id"], header_row=KEY["header_row"],
                    mapping=KEY["mapping"]).status_code == 200
    problems = staff.get(f"/api/imports/{mixed['id']}/rows",
                         params={"status": "BERMASALAH", "page_size": 100}).json()["items"]
    for row in problems:
        assert staff.patch(f"/api/imports/{mixed['id']}/rows/{row['row_number']}",
                           json={"action": "KECUALIKAN"}).status_code == 200
    assert _commit(staff, mixed["id"]).status_code == 200
    mixed_again = _upload(staff, MIXED)
    by_name = {s["name"]: s["previously_imported"] for s in mixed_again["sheets"]}
    assert by_name["Data"]["id"] == mixed["id"]
    assert by_name["Arsip"] is None
    header = staff.post(f"/api/imports/{mixed_again['id']}/header",
                        json={"sheet_name": "Arsip", "header_row": 1}).json()
    assert header["reimport"] is None


def test_second_pending_batch_blocked_at_commit(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    first, second = _upload(staff), _upload(staff)
    assert _preview(staff, first["id"]).status_code == 200
    assert _preview(staff, second["id"]).status_code == 200
    assert _commit(staff, first["id"]).status_code == 200

    # Urutan kontrak §3 commit: pemeriksaan ulang duplikat mendahului pemeriksaan impor ulang
    # (KT-111). Baris batch kedua cocok dengan usaha dari batch pertama → 409 duplikat dulu.
    blocked = _commit(staff, second["id"])
    assert blocked.status_code == 409
    error = blocked.json()["error"]
    assert error["code"] == "DUPLICATE_REVIEW_REQUIRED"
    assert error["row_numbers"] == [2, 3, 4] and error["total"] == 3
    assert _imports(import_world.session) == 3

    # Membangun ulang pratinjau tetap meminta konfirmasi impor ulang (FR-015, R19).
    again = _preview(staff, second["id"])
    assert again.status_code == 409
    error = again.json()["error"]
    assert error["code"] == "REIMPORT_CONFIRMATION_REQUIRED"
    assert error["previous_batch"]["id"] == first["id"]
    assert _imports(import_world.session) == 3

    assert _preview(staff, second["id"], ack="IMPOR_SEBELUMNYA_KELIRU").status_code == 200
    assert _continue_duplicates(staff, second["id"]) == 3
    assert _commit(staff, second["id"]).status_code == 200
    assert _imports(import_world.session) == 6


def _login(user) -> TestClient:
    from app.main import app

    client = TestClient(app)
    response = client.post("/api/auth/login",
                           json={"username": user.username, "password": TEST_PASSWORD})
    assert response.status_code == 200
    return client


def _parallel(calls) -> list:
    results: list = [None] * len(calls)
    barrier = threading.Barrier(len(calls))

    def run(i: int) -> None:
        barrier.wait()
        results[i] = calls[i]()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def test_concurrent_commits_same_file_and_sheet(import_world) -> None:
    clients = [_login(import_world.users.staf) for _ in range(2)]
    try:
        ids = [_upload(c)["id"] for c in clients]
        for client, batch_id in zip(clients, ids, strict=True):
            assert _preview(client, batch_id).status_code == 200
        results = _parallel([lambda c=c, b=b: _commit(c, b)
                             for c, b in zip(clients, ids, strict=True)])
        codes = sorted(r.status_code for r in results)
        assert codes == [200, 409], [r.text for r in results]
        loser = next(r for r in results if r.status_code == 409)
        assert loser.json()["error"]["code"] == "REIMPORT_CONFIRMATION_REQUIRED"
        assert _imports(import_world.session) == 3
    finally:
        for client in clients:
            client.close()
