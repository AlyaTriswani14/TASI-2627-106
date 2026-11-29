"""GET /api/health dan GET /api/meta (T028; contracts/api.md §3.1, FR-036)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app import db as app_db
from app.settings import Settings, get_settings
from tests.conftest import TEST_PASSWORD, World


def _settings(mode: str) -> Settings:
    return get_settings().model_copy(update={"APP_MODE": mode})


@pytest.fixture
def override_mode(client: TestClient) -> Iterator:
    def _apply(mode: str) -> None:
        client.app.dependency_overrides[get_settings] = lambda: _settings(mode)

    yield _apply
    client.app.dependency_overrides.clear()


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_503_when_database_unreachable(client: TestClient, migrated_database: str) -> None:
    # Port 1 di localhost tidak melayani PostgreSQL → koneksi gagal.
    app_db.configure_engine("postgresql+psycopg://postgres:x@127.0.0.1:1/umkm_test?connect_timeout=2")
    try:
        response = client.get("/api/health")
    finally:
        app_db.configure_engine(migrated_database)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "Layanan tidak tersedia" in response.json()["error"]["message"]


def test_meta_demo_lists_accounts_without_passwords(
    client: TestClient, world: World, override_mode
) -> None:
    override_mode("demo")
    response = client.get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "demo"
    assert body["standardization"] == {
        "status": "SIMULASI", "label": "Simulasi — belum distandardisasi",
    }
    assert body["region_reference"] == {"version_label": "uji-contoh", "is_example": True}
    accounts = {a["username"]: a for a in body["demo_accounts"]}
    assert accounts["uji.operator.a"] == {
        "username": "uji.operator.a", "role": "OPERATOR_DESA", "village_name": "Desa Uji A",
    }
    assert accounts["uji.staf"]["village_name"] is None
    raw = response.text
    assert TEST_PASSWORD not in raw
    assert "argon2" not in raw and "password" not in raw


@pytest.mark.parametrize("mode", ["development", "research"])
def test_meta_other_modes_hide_accounts(
    client: TestClient, world: World, override_mode, mode: str
) -> None:
    override_mode(mode)
    body = client.get("/api/meta").json()
    assert body["mode"] == mode
    assert "demo_accounts" not in body
