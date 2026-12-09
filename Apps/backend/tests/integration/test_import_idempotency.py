"""Idempotensi unggah dan konfirmasi impor (FR-011, SC-010, R19; T034)."""

import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models.businesses import Business
from app.models.imports import ImportBatch
from tests.conftest import TEST_PASSWORD, upload_import
from tests.fixtures import xlsx_builder as builder

PLAIN_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}
DATA = builder.build_rows(4)


def _count(db, model, *where) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model).where(*where))


def _ready_batch(staff) -> str:
    batch_id = upload_import(staff, DATA).json()["id"]
    built = staff.put(f"/api/imports/{batch_id}/preview",
                      json={"sheet_name": "Data", "header_row": 1, "mapping": PLAIN_MAPPING})
    assert built.status_code == 200, built.text
    return batch_id


def _commit(client, batch_id: str, key: str | None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(f"/api/imports/{batch_id}/commit", json={}, headers=headers)


def test_upload_and_commit_require_key(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    missing = upload_import(staff, DATA, key="")
    assert missing.status_code == 422
    assert _count(import_world.session, ImportBatch) == 0
    batch_id = _ready_batch(staff)
    assert _commit(staff, batch_id, None).status_code == 422
    assert _count(import_world.session, Business, Business.data_origin == "IMPOR") == 0


def test_same_upload_key_sequential_gives_one_batch(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    key = str(uuid.uuid4())
    first = upload_import(staff, DATA, key=key)
    second = upload_import(staff, DATA, key=key)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert _count(import_world.session, ImportBatch) == 1
    # Kunci sama dengan isi berbeda → 422.
    other = upload_import(staff, builder.build_rows(5), key=key)
    assert other.status_code == 422
    assert other.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_same_commit_key_sequential_returns_original(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    batch_id = _ready_batch(staff)
    key = str(uuid.uuid4())
    first = _commit(staff, batch_id, key)
    second = _commit(staff, batch_id, key)
    assert first.status_code == second.status_code == 200, second.text
    assert first.json() == second.json()
    assert _count(import_world.session, Business, Business.data_origin == "IMPOR") == 4
    other = _commit(staff, batch_id, str(uuid.uuid4()))
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "BATCH_STATE_CONFLICT"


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


def test_same_keys_concurrent_threads(import_world) -> None:
    clients = [_login(import_world.users.staf) for _ in range(2)]
    try:
        key = str(uuid.uuid4())
        uploads = _parallel([lambda c=c: upload_import(c, DATA, key=key) for c in clients])
        assert [r.status_code for r in uploads] == [201, 201]
        assert uploads[0].json()["id"] == uploads[1].json()["id"]
        assert _count(import_world.session, ImportBatch) == 1

        batch_id = uploads[0].json()["id"]
        built = clients[0].put(f"/api/imports/{batch_id}/preview",
                               json={"sheet_name": "Data", "header_row": 1,
                                     "mapping": PLAIN_MAPPING})
        assert built.status_code == 200
        commit_key = str(uuid.uuid4())
        commits = _parallel([lambda c=c: _commit(c, batch_id, commit_key) for c in clients])
        assert [r.status_code for r in commits] == [200, 200], [r.text for r in commits]
        assert commits[0].json()["id"] == commits[1].json()["id"] == batch_id
        assert _count(import_world.session, Business, Business.data_origin == "IMPOR") == 4
    finally:
        for client in clients:
            client.close()
