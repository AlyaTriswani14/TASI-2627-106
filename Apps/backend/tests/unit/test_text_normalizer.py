"""Normalisasi teks bersama `teks-v1` (fitur 003 T066; research R7, KT-132).

Dipakai indeks BM25, kueri, embedding simulasi, dan payload. Tanpa stemming; peta singkatan kosong.
"""

import json

from app.services.standardization import text_normalizer as tn


def test_version_is_exposed() -> None:
    assert tn.VERSION == "teks-v1"


def test_nfkc_lowercase_and_diacritics() -> None:
    # Huruf lebar penuh dan ligatur dirapikan NFKC; diakritik dibuang.
    assert tn.tokenize("ＫＯＰＩ Café ﬁlter") == ["kopi", "cafe", "filter"]
    assert tn.tokenize("Kerajinan TENUN Ulos") == ["kerajinan", "tenun", "ulos"]


def test_split_on_non_alphanumeric_and_drop_empty_tokens() -> None:
    assert tn.tokenize("kopi-bubuk/teh, (celup)...  gula_aren") == [
        "kopi", "bubuk", "teh", "celup", "gula", "aren",
    ]
    assert tn.tokenize("  ---  ") == []
    assert tn.tokenize("") == []


def test_digits_kept_as_tokens() -> None:
    assert tn.tokenize("beras 2 kg") == ["beras", "2", "kg"]


def test_fixed_function_word_list_removed() -> None:
    for word in ("yang", "dan", "di", "ke", "dari", "untuk", "dengan", "atau", "ini", "itu"):
        assert word in tn.FUNCTION_WORDS
    assert tn.tokenize("jual kopi dan teh untuk warung di pasar") == [
        "jual", "kopi", "teh", "warung", "pasar",
    ]
    assert isinstance(tn.FUNCTION_WORDS, frozenset)


def test_no_stemming() -> None:
    assert tn.tokenize("penjualan pertanian perdagangan") == [
        "penjualan", "pertanian", "perdagangan",
    ]


def test_normalize_joins_tokens_with_single_space() -> None:
    assert tn.normalize("  Jual   KOPI, dan Teh ") == "jual kopi teh"


def test_empty_abbreviation_map_changes_nothing() -> None:
    config = json.loads(tn.ABBREVIATION_FILE.read_text(encoding="utf-8"))
    assert config == {
        "version": "teks-v1",
        "status": "kosong — diisi dari data pengembangan",
        "entries": [],
    }
    assert tn.load_abbreviations() == {}
    assert tn.tokenize("jl. pdgng sembako") == ["jl", "pdgng", "sembako"]


def test_abbreviation_map_applies_per_token_when_given() -> None:
    # Struktur saja; isi peta tidak dikarang (R7). Peta uji diberikan langsung.
    assert tn.tokenize("pdgng sembako", abbreviations={"pdgng": "pedagang"}) == [
        "pedagang", "sembako",
    ]
