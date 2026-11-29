"""Log operasional tanpa URL mentah, query, header, isi permintaan, atau parameter SQL (T010).

Research R23, KT-25, KT-29, KT-33. Tanpa basis data: rute uji ditambahkan pada aplikasi dari
`create_app()`, dan keluaran logger `app` ditangkap dengan formatter yang sama dengan produksi.
"""

import io
import logging
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import Field

from app import db
from app.logging_config import LOGGING, SafeFormatter, configure_logging
from app.main import create_app
from app.schemas.errors import StrictModel

SENTINEL_NAME = "Pengusaha Penanda Rahasia"
SENTINEL_NIK = "0999777766665555"
SENTINEL_TOKEN = "token-penanda-rahasia"


class SampleBody(StrictModel):
    owner_name: str
    capital_idr: int = Field(ge=0)


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = create_app()

    @app.get("/api/_uji/usaha/{business_id}")
    def _detail(business_id: uuid.UUID, q: str | None = None) -> dict:
        return {"ok": True}

    @app.post("/api/_uji/validasi")
    def _validate(body: SampleBody) -> dict:
        return {"ok": True}

    # Tanpa `with`: lifespan tidak dijalankan sehingga tidak ada koneksi basis data.
    return TestClient(app)


@pytest.fixture
def app_log() -> Iterator[io.StringIO]:
    configure_logging()
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(SafeFormatter(LOGGING["formatters"]["kv"]["format"]))
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    try:
        yield stream
    finally:
        logger.removeHandler(handler)


def _request_lines(stream: io.StringIO) -> list[str]:
    return [line for line in stream.getvalue().splitlines() if "event=http_request" in line]


def test_access_log_uses_route_pattern_without_raw_url_or_query(
    client: TestClient, app_log: io.StringIO
) -> None:
    business_id = uuid.uuid4()
    response = client.get(
        f"/api/_uji/usaha/{business_id}",
        params={"q": f"{SENTINEL_NAME} {SENTINEL_NIK}"},
        headers={
            "Authorization": f"Bearer {SENTINEL_TOKEN}",
            "Cookie": f"umkm_session={SENTINEL_TOKEN}",
        },
    )
    assert response.status_code == 200

    lines = _request_lines(app_log)
    assert len(lines) == 1
    line = lines[0]
    assert "method=GET" in line
    assert "route=/api/_uji/usaha/{business_id}" in line
    assert "status=200" in line
    output = app_log.getvalue()
    for leaked in (str(business_id), SENTINEL_NAME, "Penanda", SENTINEL_NIK, SENTINEL_TOKEN, "q="):
        assert leaked not in output


def test_validation_failure_log_does_not_copy_input(
    client: TestClient, app_log: io.StringIO
) -> None:
    response = client.post(
        "/api/_uji/validasi",
        json={"owner_name": 1, "capital_idr": SENTINEL_NAME, "nik": SENTINEL_NIK},
    )
    assert response.status_code == 422

    lines = _request_lines(app_log)
    assert len(lines) == 1
    assert "route=/api/_uji/validasi" in lines[0] and "status=422" in lines[0]
    output = app_log.getvalue()
    assert SENTINEL_NAME not in output and SENTINEL_NIK not in output


def test_unknown_route_logged_without_raw_path(client: TestClient, app_log: io.StringIO) -> None:
    response = client.get(f"/api/{SENTINEL_NIK}/tidak-ada")
    assert response.status_code == 404

    lines = _request_lines(app_log)
    assert len(lines) == 1
    assert "route=<rute tidak dikenal>" in lines[0] and "status=404" in lines[0]
    assert SENTINEL_NIK not in app_log.getvalue()


def test_traceback_omits_exception_message(app_log: io.StringIO) -> None:
    try:
        raise ValueError(f"nilai masukan {SENTINEL_NIK} {SENTINEL_NAME}")
    except ValueError:
        logging.getLogger("app").exception("event=uji_galat")

    output = app_log.getvalue()
    assert "event=uji_galat" in output
    assert "galat=ValueError (pesan tidak dicatat)" in output
    assert SENTINEL_NIK not in output and SENTINEL_NAME not in output


def test_uvicorn_access_log_disabled_and_sql_not_echoed() -> None:
    configure_logging()
    access = logging.getLogger("uvicorn.access")
    assert not access.isEnabledFor(logging.ERROR)
    assert access.handlers == [] and access.propagate is False
    # SQL dan parameternya dicatat SQLAlchemy pada level INFO; level aplikasi WARNING.
    assert not logging.getLogger("sqlalchemy.engine").isEnabledFor(logging.INFO)


def test_engine_hides_sql_parameters() -> None:
    # Membuat engine tidak membuka koneksi; parameter SQL tidak masuk pesan galat.
    assert db.get_engine().hide_parameters is True
