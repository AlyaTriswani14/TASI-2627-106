"""Idempotensi pengiriman POST, PUT, dan ubah status (T066; FR-017, SC-004, contracts §3.4)."""

import uuid

from sqlalchemy import func, select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.idempotency import IdempotencyKey
from app.models.revisions import BusinessRevision
from tests.conftest import World
from tests.integration.test_businesses import new_payload, update_body


def test_20_identical_posts_create_single_business(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    body = new_payload(business_name="Usaha Idempoten 20x", nik="0999010101909911")

    initial_count = world.session.scalar(select(func.count()).select_from(Business))
    responses = [client.post("/api/businesses", json=body, headers=headers) for _ in range(20)]

    assert all(r.status_code == 201 for r in responses)
    ids = {r.json()["id"] for r in responses}
    assert len(ids) == 1
    assert all(r.json()["revision"] == 1 for r in responses)

    created_id = uuid.UUID(next(iter(ids)))
    world.session.expire_all()
    assert world.session.scalar(select(func.count()).select_from(Business)) == initial_count + 1
    assert (
        world.session.scalar(
            select(func.count())
            .select_from(BusinessRevision)
            .where(BusinessRevision.business_id == created_id)
        )
        == 1
    )
    assert (
        world.session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.business_id == created_id)
        )
        == 1
    )
    assert world.session.scalar(select(func.count()).select_from(IdempotencyKey)) == 1


def test_20_identical_puts_advance_single_revision(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    created = client.post(
        "/api/businesses",
        json=new_payload(),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert created.status_code == 201
    detail = created.json()
    business_id = uuid.UUID(detail["id"])

    put_headers = {"Idempotency-Key": str(uuid.uuid4())}
    put_body = update_body(detail, capital_idr=9_000_000, change_reason="KOREKSI_ISIAN")
    responses = [
        client.put(f"/api/businesses/{business_id}", json=put_body, headers=put_headers)
        for _ in range(20)
    ]

    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["revision"] == 2 for r in responses)
    assert all(r.json()["capital_idr"] == 9_000_000 for r in responses)

    world.session.expire_all()
    assert (
        world.session.scalar(
            select(func.count())
            .select_from(BusinessRevision)
            .where(BusinessRevision.business_id == business_id)
        )
        == 2
    )
    assert (
        world.session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.business_id == business_id)
        )
        == 2
    )


def test_20_identical_status_changes_advance_single_revision(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    created = client.post(
        "/api/businesses",
        json=new_payload(),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert created.status_code == 201
    business_id = uuid.UUID(created.json()["id"])

    headers = {"Idempotency-Key": str(uuid.uuid4())}
    body = {"operational_status": "BERHENTI", "reason": "KOREKSI_STATUS", "revision": 1}
    responses = [
        client.post(f"/api/businesses/{business_id}/status", json=body, headers=headers)
        for _ in range(20)
    ]

    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["revision"] == 2 for r in responses)
    assert all(r.json()["operational_status"] == "BERHENTI" for r in responses)

    world.session.expire_all()
    assert (
        world.session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.business_id == business_id)
        )
        == 2
    )


def test_reused_key_with_different_body_returns_422(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    key = str(uuid.uuid4())
    first = client.post(
        "/api/businesses",
        json=new_payload(capital_idr=2_000_000),
        headers={"Idempotency-Key": key},
    )
    assert first.status_code == 201
    business_id = first.json()["id"]

    # Kunci sama pada POST dengan isi berbeda -> 422 IDEMPOTENCY_KEY_REUSED.
    different_post = client.post(
        "/api/businesses",
        json=new_payload(capital_idr=3_000_000),
        headers={"Idempotency-Key": key},
    )
    assert different_post.status_code == 422
    assert different_post.json() == {
        "error": {
            "code": "IDEMPOTENCY_KEY_REUSED",
            "message": "Permintaan tidak dapat diproses. Muat ulang halaman lalu coba lagi.",
        }
    }

    # Kunci sama dipakai ulang pada operasi berbeda (PUT) -> 422 IDEMPOTENCY_KEY_REUSED.
    different_op = client.put(
        f"/api/businesses/{business_id}",
        json=update_body(first.json(), capital_idr=3_000_000),
        headers={"Idempotency-Key": key},
    )
    assert different_op.status_code == 422
    assert different_op.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_failed_validation_does_not_lock_idempotency_key(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    key = str(uuid.uuid4())

    failed = client.post(
        "/api/businesses",
        json=new_payload(capital_idr=None),
        headers={"Idempotency-Key": key},
    )
    assert failed.status_code == 422
    assert failed.json()["error"]["code"] == "VALIDATION_ERROR"

    world.session.expire_all()
    assert world.session.scalar(select(func.count()).select_from(IdempotencyKey)) == 0

    retried = client.post(
        "/api/businesses",
        json=new_payload(capital_idr=2_500_000),
        headers={"Idempotency-Key": key},
    )
    assert retried.status_code == 201, retried.text
    assert world.session.scalar(select(func.count()).select_from(IdempotencyKey)) == 1


def test_replay_reads_current_state_and_enforces_access(world: World, as_user) -> None:
    op_a = as_user(world.users.operator_a)
    op_b = as_user(world.users.operator_b)

    post_key = str(uuid.uuid4())
    post_body = new_payload(capital_idr=1_500_000)
    created = op_a.post("/api/businesses", json=post_body, headers={"Idempotency-Key": post_key})
    assert created.status_code == 201
    detail = created.json()

    # Ubah usaha ke revisi 2; saat POST awal diulang, respons membaca keadaan terbaru dari DB.
    updated = op_a.put(
        f"/api/businesses/{detail['id']}",
        json=update_body(detail, capital_idr=4_000_000),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert updated.status_code == 200

    replayed = op_a.post("/api/businesses", json=post_body, headers={"Idempotency-Key": post_key})
    assert replayed.status_code == 201
    assert replayed.json()["id"] == detail["id"]
    assert replayed.json()["revision"] == 2
    assert replayed.json()["capital_idr"] == 4_000_000

    # Operator desa B memakai UUID kunci yang sama untuk PUT ke record desa A -> tetap 404.
    denied = op_b.put(
        f"/api/businesses/{detail['id']}",
        json=update_body(detail, capital_idr=4_000_000),
        headers={"Idempotency-Key": post_key},
    )
    assert denied.status_code == 404
