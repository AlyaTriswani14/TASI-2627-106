"""Konfirmasi impor bersifat atomik (FR-010, SC-010; T033).

Kegagalan yang disuntikkan pada baris ke-N tidak meninggalkan usaha, identitas, revisi, audit, kunci
idempotensi, atau perubahan status batch.
"""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.idempotency import IdempotencyKey
from app.models.identity import BusinessIdentity
from app.models.imports import ImportBatch, ImportRow
from app.models.revisions import BusinessRevision
from app.services.imports import commit as commit_service
from tests.conftest import upload_import
from tests.fixtures import xlsx_builder as builder

PLAIN_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}


class InjectedFailure(RuntimeError):
    pass


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_failure_on_nth_row_rolls_back_everything(import_world, as_user, monkeypatch) -> None:
    staff = as_user(import_world.users.staf)
    batch_id = upload_import(staff, builder.build_rows(10)).json()["id"]
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": 1, "mapping": PLAIN_MAPPING})
    assert built.status_code == 200, built.text
    assert built.json()["summary"]["problem"] == 0

    db = import_world.session
    before = {model: _count(db, model) for model in
              (Business, BusinessIdentity, BusinessRevision, AuditEvent, IdempotencyKey)}

    original = commit_service.create_business_from_row
    calls = {"n": 0}

    def failing(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 6:
            raise InjectedFailure("kegagalan uji pada baris ke-6")
        return original(*args, **kwargs)

    monkeypatch.setattr(commit_service, "create_business_from_row", failing)
    with pytest.raises(InjectedFailure):
        staff.post(f"/api/imports/{batch_id}/commit", json={},
                   headers={"Idempotency-Key": str(uuid.uuid4())})
    assert calls["n"] == 6

    db.expire_all()
    after = {model: _count(db, model) for model in before}
    assert after == before
    batch = db.get(ImportBatch, uuid.UUID(batch_id))
    assert batch.status == "PRATINJAU" and batch.committed_at is None
    assert batch.created_count is None
    assert db.scalar(
        select(func.count()).select_from(ImportRow)
        .where(ImportRow.batch_id == batch.id, ImportRow.business_id.is_not(None))
    ) == 0

    # Setelah kegagalan dipulihkan, konfirmasi berhasil penuh.
    monkeypatch.setattr(commit_service, "create_business_from_row", original)
    done = staff.post(f"/api/imports/{batch_id}/commit", json={},
                      headers={"Idempotency-Key": str(uuid.uuid4())})
    assert done.status_code == 200, done.text
    assert done.json()["created_count"] == 10
