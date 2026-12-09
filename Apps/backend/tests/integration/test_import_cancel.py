"""Pembatalan batch impor (FR-016, R21; T055). Hanya berkas sintetis."""

import uuid

from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.imports import ImportBatch, ImportRow, ImportSourceFile
from tests.conftest import upload_import
from tests.fixtures import xlsx_builder as builder

PLAIN_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}
DATA = builder.build_rows(3)


def _count(db, model, *where) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model).where(*where))


def _assert_cancelled(db, batch_id: str, user_id) -> None:
    db.expire_all()
    key = uuid.UUID(batch_id)
    batch = db.get(ImportBatch, key)
    assert batch.status == "DIBATALKAN"
    assert batch.file_name is None and batch.mapping is None
    assert batch.cancelled_by == user_id and batch.cancelled_at is not None
    # Metadata jejak audit dipertahankan (R21).
    assert batch.file_sha256 and batch.uploaded_by
    assert db.get(ImportSourceFile, key) is None
    assert _count(db, ImportRow, ImportRow.batch_id == key) == 0
    events = db.scalars(select(AuditEvent.action).where(AuditEvent.import_batch_id == key)
                        .order_by(AuditEvent.id)).all()
    assert events[-1] == "IMPORT_CANCELLED"


def test_cancel_uploaded_and_preview(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    db = import_world.session
    staf_id = import_world.users.staf.id

    uploaded = upload_import(staff, DATA).json()["id"]
    assert staff.delete(f"/api/imports/{uploaded}").status_code == 204
    _assert_cancelled(db, uploaded, staf_id)

    previewed = upload_import(staff, DATA).json()["id"]
    built = staff.put(f"/api/imports/{previewed}/preview",
                      json={"sheet_name": "Data", "header_row": 1, "mapping": PLAIN_MAPPING})
    assert built.status_code == 200
    assert _count(db, ImportRow, ImportRow.batch_id == uuid.UUID(previewed)) == 3
    assert staff.delete(f"/api/imports/{previewed}").status_code == 204
    _assert_cancelled(db, previewed, staf_id)
    assert _count(db, Business, Business.data_origin == "IMPOR") == 0

    # Berkas sumber batch dibatalkan tidak dapat diunduh; tindakan lanjutan ditolak.
    assert staff.get(f"/api/imports/{previewed}/source-file").status_code == 404
    again = staff.delete(f"/api/imports/{previewed}")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "BATCH_STATE_CONFLICT"
    detail = staff.get(f"/api/imports/{previewed}").json()
    assert detail["status"] == "DIBATALKAN" and detail["file_name"] is None
    assert [e["action"] for e in detail["events"]][-1] == "IMPORT_CANCELLED"


def test_cancel_confirmed_conflicts(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    batch_id = upload_import(staff, DATA).json()["id"]
    staff.put(f"/api/imports/{batch_id}/preview",
              json={"sheet_name": "Data", "header_row": 1, "mapping": PLAIN_MAPPING})
    assert staff.post(f"/api/imports/{batch_id}/commit", json={},
                      headers={"Idempotency-Key": str(uuid.uuid4())}).status_code == 200
    response = staff.delete(f"/api/imports/{batch_id}")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "BATCH_STATE_CONFLICT"
    assert _count(import_world.session, Business, Business.data_origin == "IMPOR") == 3


def test_cancel_unknown_batch(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    assert staff.delete(f"/api/imports/{uuid.uuid4()}").status_code == 404
