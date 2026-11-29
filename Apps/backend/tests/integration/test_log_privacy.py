"""Privasi log pada proses server sebenarnya (T036; FR-029a, FR-038, research R23, KT-29).

Uvicorn dijalankan sebagai proses terpisah dengan konfigurasi log aplikasi yang sebenarnya; stdout
dan stderr ditangkap ke berkas. Tidak hanya mengandalkan caplog.
"""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote, quote_plus

import httpx
import pytest
from sqlalchemy.engine import make_url

from tests.conftest import BACKEND_DIR, DISTRICT_1, TEST_PASSWORD, VILLAGE_A, World

SENTINEL_OWNER = "Pengusaha Penanda Log"
SENTINEL_BUSINESS = "Usaha Penanda Log"
SENTINEL_NIK = "0999123412341234"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def server(world: World, database_url: str, tmp_path: Path) -> Iterator[tuple[str, Path]]:
    world.add_business(
        VILLAGE_A,
        DISTRICT_1,
        world.users.operator_a,
        business_name=SENTINEL_BUSINESS,
        owner_name=SENTINEL_OWNER,
        nik=SENTINEL_NIK,
    )
    world.session.commit()

    port = _free_port()
    log_path = tmp_path / "server.log"
    # Di Windows `localhost` diresolusi ke ::1 lebih dulu, padahal port basis data hanya dibuka
    # di 127.0.0.1 (KT-31); koneksi ke ::1 menggantung (KT-43). Proses server memakai IPv4.
    url = make_url(database_url)
    if url.host == "localhost":
        url = url.set(host="127.0.0.1")
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False),
           "APP_MODE": "demo", "PYTHONUNBUFFERED": "1"}
    with log_path.open("wb") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
             "--port", str(port)],
            cwd=BACKEND_DIR,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        base_url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    health = httpx.get(f"{base_url}/api/health", timeout=5, trust_env=False)
                    if health.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if process.poll() is not None or time.monotonic() > deadline:
                    pytest.fail("Server uji tidak dapat dijalankan:\n" + log_path.read_text())
                time.sleep(0.2)
            yield base_url, log_path
        finally:
            process.terminate()
            process.wait(timeout=15)


def _login(base_url: str, username: str) -> httpx.Client:
    client = httpx.Client(base_url=base_url, timeout=10, trust_env=False)
    response = client.post("/api/auth/login", json={"username": username,
                                                    "password": TEST_PASSWORD})
    assert response.status_code == 200
    return client


def test_server_logs_contain_no_search_terms_or_identity(
    server: tuple[str, Path], world: World
) -> None:
    base_url, log_path = server
    operator_a = _login(base_url, world.users.operator_a.username)
    operator_b = _login(base_url, world.users.operator_b.username)
    anonymous = httpx.Client(base_url=base_url, timeout=10, trust_env=False)

    # Pencarian berhasil (nama dan NIK) oleh operator desa A.
    found = operator_a.get("/api/businesses", params={"q": SENTINEL_OWNER}).json()["items"]
    assert len(found) == 1
    target = found[0]["id"]
    assert operator_a.get("/api/businesses", params={"q": SENTINEL_NIK}).json()["total"] == 1
    assert operator_a.get(f"/api/businesses/{target}").status_code == 200
    # Lintas desa: pencarian kosong dan detail 404.
    assert operator_b.get("/api/businesses", params={"q": SENTINEL_BUSINESS}).json()["total"] == 0
    assert operator_b.get(f"/api/businesses/{target}").status_code == 404
    # Tanpa sesi.
    assert anonymous.get("/api/businesses", params={"q": SENTINEL_NIK}).status_code == 401
    # Query tidak valid.
    invalid = operator_a.get("/api/businesses", params={"q": SENTINEL_OWNER, "page_size": 0})
    assert invalid.status_code == 422
    for client in (operator_a, operator_b, anonymous):
        client.close()

    time.sleep(0.5)  # beri waktu baris terakhir ditulis
    output = log_path.read_text(encoding="utf-8", errors="replace")
    # Log memang tertulis oleh proses (uji tidak kosong).
    assert "event=http_request" in output and "route=/api/businesses" in output
    assert "event=access_denied" in output

    markers = [SENTINEL_OWNER, SENTINEL_BUSINESS, SENTINEL_NIK, "Penanda", TEST_PASSWORD, target]
    for marker in markers:
        for form in {marker, quote(marker), quote_plus(marker)}:
            assert form not in output, f"penanda bocor ke log: {form!r}"
    assert "q=" not in output
