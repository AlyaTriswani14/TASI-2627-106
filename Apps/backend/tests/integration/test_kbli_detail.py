"""Kategori dan detail KBLI (fitur 003 T049; kontrak §2.2, §2.4; R6, KT-131; FR-010–FR-012)."""

import string

import pytest

from app.services.standardization import kbli_ingest
from tests.conftest import World

BASE = "/api/reference/kbli"
FORBIDDEN_KEYS = {"risiko", "risk", "perizinan", "izin", "pb_umku", "konversi", "kbli_2020",
                  "oss", "business", "village", "nik"}


@pytest.fixture
def kbli_world(world: World) -> World:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    return world


@pytest.fixture
def staf(kbli_world: World, as_user):
    return as_user(kbli_world.users.staf)


def _keys(value) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, inner in value.items():
            found.add(key.lower())
            found |= _keys(inner)
    elif isinstance(value, list):
        for inner in value:
            found |= _keys(inner)
    return found


def test_categories_22_items_a_to_v(staf) -> None:
    response = staf.get(f"{BASE}/categories")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"version", "items"}
    assert body["version"]["version_label"] == "KBLI 2025"
    assert body["version"]["pdf_match_status"] == "BELUM_DICOCOKKAN"
    items = body["items"]
    assert [i["code"] for i in items] == list(string.ascii_uppercase[:22])
    for item in items:
        assert set(item) == {"code", "title", "major_group_count"}
        assert item["title"]
        assert item["major_group_count"] >= 1
    assert sum(i["major_group_count"] for i in items) == 87
    assert not (_keys(body) & FORBIDDEN_KEYS)


def test_detail_kelompok_10794_path_and_no_children(staf) -> None:
    response = staf.get(f"{BASE}/10794")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"entry", "path", "children", "version"}
    entry = body["entry"]
    assert set(entry) == {"level", "code", "title", "description", "book_page", "pdf_page"}
    assert entry["level"] == "KELOMPOK"
    assert entry["code"] == "10794"
    assert "KERIPIK" in entry["title"]
    assert entry["description"]
    assert str(entry["book_page"]).isdigit() and str(entry["pdf_page"]).isdigit()
    path = body["path"]
    assert [(p["level"], p["code"]) for p in path] == [
        ("KATEGORI", "C"), ("GOLONGAN_POKOK", "10"), ("GOLONGAN", "107"),
        ("SUBGOLONGAN", "1079"), ("KELOMPOK", "10794"),
    ]
    assert [p.get("current", False) for p in path] == [False, False, False, False, True]
    assert all(p["title"] for p in path)
    assert body["children"] == []
    assert set(body["version"]) >= {"version_label", "publication", "pdf_match_status"}
    assert body["version"]["pdf_match_status"] == "BELUM_DICOCOKKAN"
    assert not (_keys(body) & FORBIDDEN_KEYS)


def test_detail_golongan_pokok_children_sorted(staf) -> None:
    body = staf.get(f"{BASE}/10").json()
    assert body["entry"]["level"] == "GOLONGAN_POKOK"
    assert [(p["code"], p.get("current", False)) for p in body["path"]] == [
        ("C", False), ("10", True)
    ]
    children = body["children"]
    assert children
    codes = [c["code"] for c in children]
    assert codes == sorted(codes)
    assert all(c["level"] == "GOLONGAN" and c["code"].startswith("10") for c in children)
    assert "107" in codes
    for child in children:
        assert set(child) == {"level", "code", "title"}


def test_detail_category_children_are_major_groups(staf) -> None:
    body = staf.get(f"{BASE}/C").json()
    assert body["entry"]["level"] == "KATEGORI"
    assert [p["code"] for p in body["path"]] == ["C"]
    assert body["path"][0]["current"] is True
    codes = [c["code"] for c in body["children"]]
    assert codes == sorted(codes)
    assert "10" in codes
    assert all(c["level"] == "GOLONGAN_POKOK" for c in body["children"])


def test_lowercase_category_normalized(staf) -> None:
    response = staf.get(f"{BASE}/c")
    assert response.status_code == 200
    assert response.json()["entry"]["code"] == "C"


@pytest.mark.parametrize("code", ["99999", "W", "1079x", "010"])
def test_unknown_code_404_without_suggestion(staf, code: str) -> None:
    response = staf.get(f"{BASE}/{code}")
    assert response.status_code == 404, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "KBLI_NOT_FOUND"
    assert body["error"]["message"] == "Kode tidak ditemukan pada KBLI 2025."
    assert "candidates" not in body["error"]


def test_static_routes_not_captured_by_code(staf) -> None:
    assert staf.get(f"{BASE}/version").status_code == 200
    assert staf.get(f"{BASE}/categories").status_code == 200


def test_not_loaded_503(world: World, as_user) -> None:
    client = as_user(world.users.staf)
    for url in (f"{BASE}/categories", BASE, f"{BASE}/10794"):
        response = client.get(url)
        assert response.status_code == 503, url
        assert response.json()["error"]["code"] == "KBLI_NOT_LOADED"
