"""GET /api/reference/kbli — pencarian berperingkat (fitur 003 T047–T048; kontrak §2.3; R5, KT-130).

Kamus yang dipakai adalah kamus resmi yang dilacak Git; tidak ada data dinas.
"""

import pytest
from sqlalchemy import select

from app.models.kbli import KBLI_LEVELS, KbliEntry
from app.services.standardization import kbli_ingest
from tests.conftest import World

URL = "/api/reference/kbli"
LEVEL_ORDER = {level: i for i, level in enumerate(KBLI_LEVELS)}
MATCH_ORDER = {"KODE_PERSIS": 0, "AWALAN_KODE": 1, "JUDUL": 2, "URAIAN": 3}
TOTAL_ENTRIES = 22 + 87 + 257 + 519 + 1559  # 2.444 kode kamus resmi


@pytest.fixture
def kbli_world(world: World) -> World:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    return world


@pytest.fixture
def staf(kbli_world: World, as_user):
    return as_user(kbli_world.users.staf)


def _search(client, **params):
    response = client.get(URL, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _rank_key(item: dict) -> tuple:
    return (MATCH_ORDER[item["match"]], LEVEL_ORDER[item["level"]], item["code"])


def test_response_shape_and_default_page(staf) -> None:
    body = _search(staf, q="keripik")
    assert set(body) == {"items", "total", "page", "page_size"}
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total"] >= 1
    for item in body["items"]:
        assert set(item) == {"level", "code", "title", "match", "snippet"}


def test_code_query_ranks_exact_then_prefix_then_title_then_description(staf) -> None:
    body = _search(staf, q="011", page_size=50)
    items = body["items"]
    assert items[0]["code"] == "011"
    assert items[0]["match"] == "KODE_PERSIS"
    # Awalan kode: 0111, 0112, …, 01111, … (bukan kode persis).
    prefix = [i for i in items if i["match"] == "AWALAN_KODE"]
    assert prefix and all(i["code"].startswith("011") and i["code"] != "011" for i in prefix)
    assert [_rank_key(i) for i in items] == sorted(_rank_key(i) for i in items)


def test_exact_five_digit_code_first(staf) -> None:
    body = _search(staf, q="01111")
    assert body["items"][0]["code"] == "01111"
    assert body["items"][0]["level"] == "KELOMPOK"
    assert body["items"][0]["match"] == "KODE_PERSIS"


@pytest.mark.parametrize("q", ["C", "c", " c ", "c.", "(C)"])
def test_category_letter_normalized(staf, q: str) -> None:
    body = _search(staf, q=q)
    first = body["items"][0]
    assert first["code"] == "C"
    assert first["level"] == "KATEGORI"
    assert first["match"] == "KODE_PERSIS"


def test_edge_punctuation_trimmed_for_free_text(staf) -> None:
    plain = _search(staf, q="keripik", page_size=50)
    noisy = _search(staf, q="  ...Keripik!!  ", page_size=50)
    assert noisy["total"] == plain["total"]
    assert [i["code"] for i in noisy["items"]] == [i["code"] for i in plain["items"]]


def test_free_text_ranks_title_before_description(staf) -> None:
    body = _search(staf, q="keripik", page_size=50)
    items = body["items"]
    assert items, "kata 'keripik' ada di judul 10794"
    assert {i["match"] for i in items} <= {"JUDUL", "URAIAN"}
    assert any(i["code"] == "10794" and i["match"] == "JUDUL" for i in items)
    assert [_rank_key(i) for i in items] == sorted(_rank_key(i) for i in items)


@pytest.mark.parametrize("q", ["a%n", "i%a", "1_7", "a__a"])
def test_like_wildcards_are_escaped(staf, q: str) -> None:
    # `%`/`_` di tepi ikut terbuang sebagai tanda baca tepi (R5), jadi wildcard diuji di tengah.
    # Bila tidak di-escape, kata kunci ini cocok dengan ratusan entri; ter-escape tidak ada yang
    # memuat teks harfiah itu.
    body = _search(staf, q=q)
    assert body["total"] == 0


def test_edge_wildcards_trimmed_as_punctuation(staf) -> None:
    assert _search(staf, q="%keripik%")["total"] == _search(staf, q="keripik")["total"]


@pytest.mark.parametrize("level", list(KBLI_LEVELS))
def test_level_filter(staf, level: str) -> None:
    body = _search(staf, q="industri", level=level, page_size=50)
    assert body["items"]
    assert all(i["level"] == level for i in body["items"])


def test_level_semua_is_default(staf) -> None:
    default = _search(staf, q="industri")["total"]
    assert default == _search(staf, q="industri", level="SEMUA")["total"]


def test_empty_query_lists_level_in_code_order(staf) -> None:
    body = _search(staf, level="KATEGORI", page_size=50)
    assert body["total"] == 22
    codes = [i["code"] for i in body["items"]]
    assert codes == sorted(codes)
    assert codes[0] == "A" and codes[-1] == "V"
    everything = _search(staf)
    assert everything["total"] == TOTAL_ENTRIES
    assert everything["page_size"] == 20
    assert len(everything["items"]) == 20


def test_whitespace_only_query_is_empty_query(staf) -> None:
    assert _search(staf, q="   ", level="GOLONGAN_POKOK")["total"] == 87


def test_paging(staf) -> None:
    first = _search(staf, level="KELOMPOK", page=1, page_size=50)
    second = _search(staf, level="KELOMPOK", page=2, page_size=50)
    assert first["total"] == second["total"] == 1559
    assert len(first["items"]) == len(second["items"]) == 50
    assert first["items"][-1]["code"] < second["items"][0]["code"]
    past = _search(staf, level="KELOMPOK", page=999, page_size=50)
    assert past["items"] == [] and past["total"] == 1559


@pytest.mark.parametrize(
    "params",
    [
        {"level": "TIDAK_ADA"},
        {"level": "kelompok"},
        {"page": 0},
        {"page": -1},
        {"page_size": 0},
        {"page_size": 51},
        {"page": "satu"},
        {"q": "x" * 101},
    ],
)
def test_invalid_params_422(staf, params: dict) -> None:
    response = staf.get(URL, params=params)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_snippet_is_short_and_around_match(staf) -> None:
    body = _search(staf, q="peyek", page_size=50)
    assert body["items"]
    for item in body["items"]:
        snippet = item["snippet"]
        # ±80 karakter di sekitar kecocokan + elipsis di kedua sisi.
        assert len(snippet) <= 80 * 2 + len("peyek") + 2
        if item["match"] in {"JUDUL", "URAIAN"}:
            assert "peyek" in snippet.lower()


def test_snippet_for_code_match_comes_from_description(staf) -> None:
    item = _search(staf, q="10794")["items"][0]
    assert item["snippet"]
    assert len(item["snippet"]) <= 80 * 2 + 2


def test_query_not_in_app_log(staf, app_caplog) -> None:
    marker = "penandarahasiaq"
    app_caplog.clear()
    staf.get(URL, params={"q": marker})
    staf.get(URL, params={"q": marker, "level": "TIDAK_SAH"})
    staf.get(URL, params={"q": marker * 10})
    assert app_caplog.records, "log akses harus tetap tercatat (pola rute)"
    assert marker not in app_caplog.text


def test_every_code_exact_search_ranks_first(kbli_world: World, staf) -> None:
    """SC-005: 100% kode kamus (2.444 = 22 + 87 + 257 + 519 + 1.559) berada di urutan pertama."""
    codes = kbli_world.session.scalars(select(KbliEntry.code)).all()
    assert len(codes) == TOTAL_ENTRIES
    misses = []
    for code in codes:
        items = staf.get(URL, params={"q": code, "page_size": 1}).json()["items"]
        if not items or items[0]["code"] != code or items[0]["match"] != "KODE_PERSIS":
            misses.append(code)
    assert misses == []


def test_dictionary_has_no_non_ascii_letters(kbli_world: World) -> None:
    """Prasyarat KT-159: ILIKE `COLLATE "C"` hanya melipat huruf ASCII.

    Bila versi kamus mendatang memuat huruf non-ASCII, uji ini gagal dan pencocokan perlu ditinjau.
    """
    rows = kbli_world.session.execute(select(KbliEntry.title, KbliEntry.description)).all()
    letters = {ch for title, desc in rows for ch in title + desc if ord(ch) > 127 and ch.isalpha()}
    assert letters == set()
