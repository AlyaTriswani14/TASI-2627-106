"""Normalisasi modal `modal-v1` (research R12, SC-007; T006).

Sel ditulis seperti keluaran pembaca .xlsx: `{"t": tipe, "v": teks}` (R2). `t = "s"` teks,
`"n"` angka (teks repr tanpa pembulatan), `"f"` rumus tanpa nilai tersimpan.
"""

import pytest

from app.services.quality.capital import CAPITAL_RULE_VERSION, normalize_capital


def s(text: str) -> dict:
    return {"t": "s", "v": text}


def n(text: str) -> dict:
    return {"t": "n", "v": text}


# Daftar SC-007 di research R12 beserta nilai yang diharapkan.
NORMALIZED = [
    ("2,5 jt", 2_500_000),
    ("Rp 1.500.000", 1_500_000),
    ("1.500.000,00", 1_500_000),
    ("1,500,000", 1_500_000),
    ("500 rb", 500_000),
    ("2 juta", 2_000_000),
    ("1,5 miliar", 1_500_000_000),
    ("Rp1.500.000,-", 1_500_000),
    ("0", 0),
    ("Rp. 2.500.000", 2_500_000),
    ("IDR 750.000", 750_000),
    ("2500000", 2_500_000),
    ("1,5 milyar", 1_500_000_000),
    ("3 ribu", 3_000),
    ("Rp 1.500", 1_500),
    ("1.500.000.-", 1_500_000),
]

AMBIGUOUS_TEXT = [
    "2 M",
    "2m",
    "1-2 juta",
    "2.5",
    "2,5",
    "1.500",
    "2,500",
    "sekitar 3 juta",
    "±2jt",
    "500k",
    "1.500.000,50",
    "1,2345rb",
    "kurang lebih 2 juta",
    "2 s/d 3 juta",
    "2 sampai 3 juta",
    "2 atau 3 juta",
    "~2 juta",
    "+-2 juta",
    "2jtjt",
    "1.500rb",
    "1.500,000",
]


@pytest.mark.parametrize(("text", "expected"), NORMALIZED)
def test_text_normalized(text: str, expected: int) -> None:
    assert normalize_capital(s(text)) == ("NORMALISASI", expected)


def test_integer_number_cell_is_ok_without_normalization() -> None:
    # Tafsiran 3: sel angka bulat → nilai itu tanpa temuan "modal dinormalisasi".
    assert normalize_capital(n("2500000")) == ("OK", 2_500_000)
    assert normalize_capital(n("0")) == ("OK", 0)
    assert normalize_capital(n("2500000.0")) == ("OK", 2_500_000)


@pytest.mark.parametrize("text", AMBIGUOUS_TEXT)
def test_ambiguous_text(text: str) -> None:
    assert normalize_capital(s(text)) == ("AMBIGU", None)


def test_fractional_number_cell_is_ambiguous() -> None:
    assert normalize_capital(n("2500000.5")) == ("AMBIGU", None)


@pytest.mark.parametrize("cell", [s("-500000"), s("Rp -500.000"), n("-1"), n("-2500000.5")])
def test_negative(cell: dict) -> None:
    assert normalize_capital(cell) == ("NEGATIF", None)


@pytest.mark.parametrize("cell", [s("dua juta"), s("abc"), {"t": "b", "v": "TRUE"},
                                  {"t": "d", "v": "2026-01-15T00:00:00"},
                                  {"t": "e", "v": "#VALUE!"}])
def test_not_a_number(cell: dict) -> None:
    assert normalize_capital(cell) == ("BUKAN_ANGKA", None)


@pytest.mark.parametrize("cell", [None, s(""), s("   "), s("-"), s(" – "), s("—")])
def test_empty_is_never_zero(cell: dict | None) -> None:
    assert normalize_capital(cell) == ("KOSONG", None)


def test_formula_without_stored_value() -> None:
    assert normalize_capital({"t": "f", "v": None}) == ("RUMUS_TANPA_NILAI", None)


def test_value_above_supported_limit_is_ambiguous() -> None:
    assert normalize_capital(s("99999999999 miliar")) == ("AMBIGU", None)
    assert normalize_capital(n("1e+20")) == ("AMBIGU", None)


ALL_CASES = (
    [s(text) for text, _ in NORMALIZED]
    + [s(text) for text in AMBIGUOUS_TEXT]
    + [n("2500000"), n("2500000.5"), n("-1"), s("-"), None, {"t": "f", "v": None}]
)


def test_repeated_calls_give_same_result() -> None:
    first = [normalize_capital(cell) for cell in ALL_CASES]
    second = [normalize_capital(cell) for cell in ALL_CASES]
    assert first == second


def test_no_ambiguous_case_returns_a_number() -> None:
    for cell in ALL_CASES:
        status, value = normalize_capital(cell)
        if status in ("AMBIGU", "NEGATIF", "BUKAN_ANGKA", "KOSONG", "RUMUS_TANPA_NILAI"):
            assert value is None
        else:
            assert isinstance(value, int) and value >= 0


def test_rule_version_constant() -> None:
    assert CAPITAL_RULE_VERSION == "modal-v1"
