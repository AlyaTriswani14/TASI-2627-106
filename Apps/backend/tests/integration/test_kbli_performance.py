"""Kinerja penjelajah KBLI (fitur 003 T051; SC-004).

Satu pengukuran di laptop pengembang lewat `TestClient` atas kamus penuh (2.444 kode). Ini bukan
klaim KNF-07 dan bukan hasil penelitian.
"""

import random
import time

import pytest

from app.services.standardization import kbli_ingest
from tests.conftest import World

QUERIES = ("keripik", "industri", "10794", "011", "C", "pertanian", "jasa", "perdagangan eceran",
           "kopi", "47", "roti", "tenun", "bengkel", "a", "ikan")
DETAILS = ("10794", "C", "10", "107", "1079", "01111", "47111", "G", "96", "A")
LEVELS = ("SEMUA", "KATEGORI", "GOLONGAN_POKOK", "GOLONGAN", "SUBGOLONGAN", "KELOMPOK")


@pytest.fixture
def kbli_world(world: World) -> World:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    return world


def test_200_mixed_requests_p95_under_one_second(kbli_world: World, as_user) -> None:
    client = as_user(kbli_world.users.operator_a)
    rng = random.Random(20261209)
    durations: list[float] = []
    for i in range(200):
        if i % 2 == 0:
            params = {"q": rng.choice(QUERIES), "level": rng.choice(LEVELS)}
            start = time.perf_counter()
            response = client.get("/api/reference/kbli", params=params)
        else:
            start = time.perf_counter()
            response = client.get(f"/api/reference/kbli/{rng.choice(DETAILS)}")
        durations.append(time.perf_counter() - start)
        assert response.status_code == 200, response.text
    durations.sort()
    p95 = durations[int(len(durations) * 0.95) - 1]
    print(f"\nSC-004 lokal: p95={p95 * 1000:.0f} ms, maks={durations[-1] * 1000:.0f} ms")
    assert p95 < 1.0
