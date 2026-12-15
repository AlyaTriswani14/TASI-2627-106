"""GET /api/reference/kbli/version (fitur 003 T039; kontrak §2.1, §4; US1 #5)."""

import pytest

from app.services.standardization import kbli_ingest
from tests.conftest import World

OFFICIAL_SHA256 = "d29cce653e1300a724753a129a9a0eb7579af032563dab7e746c2bdb070b167d"
URL = "/api/reference/kbli/version"


@pytest.fixture
def kbli_world(world: World) -> World:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    return world


@pytest.mark.parametrize("who", ["operator_a", "operator_tanpa_desa", "staf", "pimpinan"])
def test_all_roles_read_version(kbli_world: World, as_user, who: str) -> None:
    response = as_user(getattr(kbli_world.users, who)).get(URL)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {
        "version_label", "publication", "source_filename", "source_sha256", "entry_counts",
        "pdf_match_status", "pdf_matched_at", "loaded_at",
    }
    assert body["version_label"] == "KBLI 2025"
    assert body["publication"] == "Peraturan BPS Nomor 7 Tahun 2025, publikasi 03100.25003"
    assert body["source_filename"] == "Kamus_KBLI_2025.xlsx"
    assert body["source_sha256"] == OFFICIAL_SHA256
    assert body["entry_counts"] == {
        "KATEGORI": 22, "GOLONGAN_POKOK": 87, "GOLONGAN": 257, "SUBGOLONGAN": 519,
        "KELOMPOK": 1559,
    }
    assert body["pdf_match_status"] == "BELUM_DICOCOKKAN"
    assert body["pdf_matched_at"] is None
    assert body["loaded_at"]


def test_without_session_reads_version(kbli_world: World, as_user) -> None:
    response = as_user(None).get(URL)
    assert response.status_code == 200, response.text
    assert response.json()["version_label"] == "KBLI 2025"


def test_not_loaded_503(world: World, as_user) -> None:
    response = as_user(world.users.staf).get(URL)
    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "KBLI_NOT_LOADED"
    assert body["message"] == "Kamus KBLI 2025 belum dimuat."
