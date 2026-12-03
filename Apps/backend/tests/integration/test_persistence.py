"""Persistensi data setelah engine dilepas dan dibuat ulang (T095; SC-003, SC-005)."""

import uuid

from fastapi.testclient import TestClient

from app import db as app_db
from app.main import app
from tests.conftest import TEST_PASSWORD, World
from tests.integration.test_businesses import create, update_body


def test_record_persists_identically_after_engine_dispose_and_recreate(
    world: World, as_user, clean_db: str
) -> None:
    client = as_user(world.users.operator_a)
    created = create(
        client,
        nik="0009010101900099",
        nib="0012345678901",
        phone="00812345678",
        capital_idr=2_500_000,
        business_name="Usaha Persistensi Nol Awal",
    )
    assert created.status_code == 201, created.text
    detail_1 = created.json()
    business_id = detail_1["id"]

    updated = client.put(
        f"/api/businesses/{business_id}",
        json=update_body(detail_1, years_operating=6, change_reason="PEMUTAKHIRAN_USAHA"),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert updated.status_code == 200, updated.text

    # Buang dan bangun ulang engine SQLAlchemy (mensimulasikan restart layanan/koneksi baru).
    world.session.close()
    app_db.configure_engine(clean_db)

    with TestClient(app) as fresh_client:
        login = fresh_client.post(
            "/api/auth/login",
            json={"username": world.users.operator_a.username, "password": TEST_PASSWORD},
        )
        assert login.status_code == 200
        reloaded = fresh_client.get(f"/api/businesses/{business_id}")
        assert reloaded.status_code == 200, reloaded.text
        body = reloaded.json()
        assert body["nik"] == "0009010101900099"
        assert body["nib"] == "0012345678901"
        assert body["phone"] == "00812345678"
        assert body["capital_idr"] == 2_500_000
        assert body["years_operating"] == 6
        assert body["revision"] == 2
