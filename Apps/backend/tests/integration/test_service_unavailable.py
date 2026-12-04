"""Kegagalan koneksi basis data menghasilkan 503 SERVICE_UNAVAILABLE tanpa data tersimpan (T096)."""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import db as app_db
from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.revisions import BusinessRevision
from tests.conftest import World
from tests.integration.test_businesses import new_payload, update_body

EXPECTED_503 = {
    "error": {
        "code": "SERVICE_UNAVAILABLE",
        "message": "Layanan tidak tersedia. Isian Anda belum tersimpan; coba lagi beberapa saat.",
    }
}


def test_post_and_put_return_503_on_database_connection_error_without_saving(
    world: World, as_user, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = as_user(world.users.operator_a)
    initial_biz = world.session.scalar(select(func.count()).select_from(Business))
    initial_rev = world.session.scalar(select(func.count()).select_from(BusinessRevision))
    initial_audit = world.session.scalar(select(func.count()).select_from(AuditEvent))

    detail_a = client.get(f"/api/businesses/{world.businesses.a.id}").json()

    def _broken_commit(_self) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(Session, "commit", _broken_commit)

    post_resp = client.post(
        "/api/businesses",
        json=new_payload(business_name="Usaha Gagal 503", nik="0999010101907777"),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert post_resp.status_code == 503
    assert post_resp.json() == EXPECTED_503

    put_resp = client.put(
        f"/api/businesses/{world.businesses.a.id}",
        json=update_body(detail_a, capital_idr=9_999_999),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert put_resp.status_code == 503
    assert put_resp.json() == EXPECTED_503

    monkeypatch.undo()
    world.session.expire_all()
    assert world.session.scalar(select(func.count()).select_from(Business)) == initial_biz
    assert world.session.scalar(select(func.count()).select_from(BusinessRevision)) == initial_rev
    assert world.session.scalar(select(func.count()).select_from(AuditEvent)) == initial_audit
    assert world.session.get(Business, world.businesses.a.id).revision == 1


def test_unreachable_database_port_returns_503(world: World, as_user, clean_db: str) -> None:
    client = as_user(world.users.operator_a)
    app_db.configure_engine("postgresql+psycopg://postgres:x@127.0.0.1:1/umkm?connect_timeout=1")
    try:
        health = client.get("/api/health")
        assert health.status_code == 503
        assert health.json() == EXPECTED_503

        post = client.post(
            "/api/businesses",
            json=new_payload(),
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert post.status_code == 503
        assert post.json() == EXPECTED_503
    finally:
        app_db.configure_engine(clean_db)
