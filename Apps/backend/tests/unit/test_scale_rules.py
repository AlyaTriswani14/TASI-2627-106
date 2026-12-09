"""Aturan skala usaha PP 7/2021 Pasal 35 (SC-008, FR-023–FR-025, R13, R14; fitur 002 T085).

Batas diambil dari isi `pp7-2021-v1` di migrasi 0006 (isi yang sama dengan basis data; tidak dapat
diubah oleh trigger). Rentang kisaran sintetis dipakai untuk menguji batas penjualan tepat di
2/15/50 miliar karena pemetaan kisaran contoh S1–S4 tidak menyentuh batas itu.
"""

import copy
import importlib.util
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.quality import scale
from app.services.quality.scale import (
    SCALE_LOGIC_VERSION,
    classify_by_capital,
    classify_by_sales_band,
)

MIGRATION_0006 = (
    Path(__file__).resolve().parents[2] / "migrations" / "versions"
    / "0006_trigger_aturan_fitur_002.py"
)
BELUM = "BELUM_DAPAT_DITENTUKAN"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0006_scale", MIGRATION_0006)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = _migration()
RULE = M.SCALE_RULE_CONTENT


def _with_bands(bands: dict) -> dict:
    content = copy.deepcopy(RULE)
    content["sales_band_ranges"]["bands"] = bands
    return content


# --- Modal (Pasal 35 ayat 3; US5-1, US5-2) ---------------------------------------------------

@pytest.mark.parametrize(
    ("capital", "expected"),
    [
        (0, ("MIKRO", None)),
        (300_000_000, ("MIKRO", None)),
        (1_000_000_000, ("MIKRO", None)),
        (1_000_000_001, ("KECIL", None)),
        (5_000_000_000, ("KECIL", None)),
        (5_000_000_001, ("MENENGAH", None)),
        (10_000_000_000, ("MENENGAH", None)),
        (10_000_000_001, ("DI_ATAS_MENENGAH", None)),
        (None, (BELUM, "MODAL_KOSONG")),
    ],
)
def test_capital_bounds_inclusive(capital, expected) -> None:
    assert classify_by_capital(capital, RULE) == expected


# --- Kisaran penjualan contoh (Pasal 35 ayat 5; US5-3) --------------------------------------

@pytest.mark.parametrize(
    ("band", "expected"),
    [
        ("S1", ("MIKRO", None)),
        ("S2", ("MIKRO", None)),
        ("S3", ("MIKRO", None)),
        ("S4", (BELUM, "KISARAN_MELINTASI_BATAS")),
        (None, (BELUM, "KISARAN_KOSONG")),
        ("", (BELUM, "KISARAN_KOSONG")),
        ("S9", (BELUM, "KISARAN_TIDAK_DIKENAL")),
    ],
)
def test_example_sales_bands(band, expected) -> None:
    assert classify_by_sales_band(band, RULE) == expected


@pytest.mark.parametrize(
    ("bounds", "expected"),
    [
        # Batas atas eksklusif: [bawah, atas) → nilai terbesar = atas − 1.
        ((0, 2_000_000_001), ("MIKRO", None)),
        ((0, 2_000_000_002), (BELUM, "KISARAN_MELINTASI_BATAS")),
        ((2_000_000_000, 2_000_000_001), ("MIKRO", None)),
        ((2_000_000_000, 3_000_000_000), (BELUM, "KISARAN_MELINTASI_BATAS")),
        ((2_000_000_001, 15_000_000_001), ("KECIL", None)),
        ((2_000_000_001, 15_000_000_002), (BELUM, "KISARAN_MELINTASI_BATAS")),
        ((15_000_000_001, 50_000_000_001), ("MENENGAH", None)),
        ((15_000_000_001, 50_000_000_002), (BELUM, "KISARAN_MELINTASI_BATAS")),
        ((50_000_000_001, 60_000_000_000), ("DI_ATAS_MENENGAH", None)),
        # Tak berbatas atas: hanya ditetapkan bila batas bawahnya sudah di atas Usaha Menengah.
        ((50_000_000_001, None), ("DI_ATAS_MENENGAH", None)),
        ((50_000_000_000, None), (BELUM, "KISARAN_MELINTASI_BATAS")),
        ((0, None), (BELUM, "KISARAN_MELINTASI_BATAS")),
        ((20_000_000_000, None), (BELUM, "KISARAN_MELINTASI_BATAS")),
    ],
)
def test_synthetic_sales_ranges_at_bounds(bounds, expected) -> None:
    content = _with_bands({"X": list(bounds)})
    assert classify_by_sales_band("X", content) == expected


def test_both_empty_gives_reason_per_criterion() -> None:
    # US5-4: masing-masing kriteria membawa alasannya sendiri.
    assert classify_by_capital(None, RULE) == (BELUM, "MODAL_KOSONG")
    assert classify_by_sales_band(None, RULE) == (BELUM, "KISARAN_KOSONG")


def test_bounds_come_from_rule_not_code() -> None:
    # Pasal 35 ayat (7): nominal dapat diubah lewat versi aturan baru tanpa mengubah logika.
    content = copy.deepcopy(RULE)
    content["capital_upper_bounds"] = {"MIKRO": 100, "KECIL": 200, "MENENGAH": 300}
    assert classify_by_capital(100, content) == ("MIKRO", None)
    assert classify_by_capital(101, content) == ("KECIL", None)
    assert classify_by_capital(301, content) == ("DI_ATAS_MENENGAH", None)


# --- Hasil gabungan untuk tampilan (FR-025, FR-028; contracts 002 §2) ------------------------

def test_scale_result_separate_criteria_without_single_scale() -> None:
    rule = SimpleNamespace(version_label=M.SCALE_RULE_LABEL, is_example=True, content=RULE)
    result = scale.scale_result(300_000_000, "S4", rule)
    assert set(result) == {
        "by_capital", "by_sales", "rule_version", "rule_is_example", "single_policy_status",
        "note", "computed_at",
    }
    assert result["by_capital"] == {
        "value": "MIKRO", "label": "Usaha Mikro", "reason": None, "reason_label": None,
    }
    assert result["by_sales"] == {
        "value": BELUM, "label": "Belum dapat ditentukan",
        "reason": "KISARAN_MELINTASI_BATAS",
        "reason_label": "Kisaran penjualan melintasi batas",
    }
    assert result["rule_version"] == "pp7-2021-v1"
    assert result["rule_is_example"] is True
    assert result["single_policy_status"] == "BELUM_AKTIF"
    assert "tanah dan bangunan" in result["note"]
    assert result["computed_at"] is None


def test_scale_columns_for_storage() -> None:
    rule = SimpleNamespace(id="id-aturan", version_label=M.SCALE_RULE_LABEL, is_example=True,
                           content=RULE)
    columns = scale.scale_columns(None, "S1", rule, computed_at="sekarang")
    assert columns == {
        "scale_by_capital": BELUM,
        "scale_by_capital_reason": "MODAL_KOSONG",
        "scale_by_sales": "MIKRO",
        "scale_by_sales_reason": None,
        "scale_rule_version_id": "id-aturan",
        "scale_logic_version": SCALE_LOGIC_VERSION,
        "scale_computed_at": "sekarang",
    }


SINGLE_SCALE_NAME = re.compile(
    r"single_scale|scale_single|tunggal|overall|final_scale|combined|classify_scale$|"
    r"business_scale|scale_of|main_scale",
    re.IGNORECASE,
)


def test_no_single_scale_function_or_attribute() -> None:
    # FR-025: tidak ada fungsi atau atribut yang menghitung skala tunggal.
    offending = [name for name in dir(scale) if SINGLE_SCALE_NAME.search(name)]
    assert offending == []
    rule = SimpleNamespace(version_label=M.SCALE_RULE_LABEL, is_example=True, content=RULE)
    result = scale.scale_result(1, "S1", rule)
    assert not {"value", "scale", "label", "scale_value"} & set(result)


# --- Tabel emas per versi aturan (R14, KT-79) -------------------------------------------------
# Perubahan logika yang mengubah tabel ini wajib menaikkan SCALE_LOGIC_VERSION, lalu tabel versi
# logika lama dipertahankan di sini dan tabel baru ditambahkan.

GOLDEN_LOGIC_VERSION = "skala-logika-v1"
GOLDEN: dict[str, dict[tuple[int | None, str | None], tuple]] = {
    "pp7-2021-v1": {
        (None, None): ((BELUM, "MODAL_KOSONG"), (BELUM, "KISARAN_KOSONG")),
        (0, "S1"): (("MIKRO", None), ("MIKRO", None)),
        (300_000_000, "S4"): (("MIKRO", None), (BELUM, "KISARAN_MELINTASI_BATAS")),
        (1_000_000_000, "S2"): (("MIKRO", None), ("MIKRO", None)),
        (1_000_000_001, "S3"): (("KECIL", None), ("MIKRO", None)),
        (5_000_000_000, None): (("KECIL", None), (BELUM, "KISARAN_KOSONG")),
        (5_000_000_001, "S9"): (("MENENGAH", None), (BELUM, "KISARAN_TIDAK_DIKENAL")),
        (10_000_000_000, "S4"): (("MENENGAH", None), (BELUM, "KISARAN_MELINTASI_BATAS")),
        (10_000_000_001, "S1"): (("DI_ATAS_MENENGAH", None), ("MIKRO", None)),
    },
}
RULE_CONTENT_BY_VERSION = {M.SCALE_RULE_LABEL: RULE}


def test_golden_table_per_rule_version() -> None:
    assert SCALE_LOGIC_VERSION == GOLDEN_LOGIC_VERSION, (
        "Versi logika berubah: tambahkan tabel emas versi baru dan pertahankan yang lama."
    )
    assert set(GOLDEN) == set(RULE_CONTENT_BY_VERSION)
    for version, table in GOLDEN.items():
        content = RULE_CONTENT_BY_VERSION[version]
        for (capital, band), (by_capital, by_sales) in table.items():
            assert classify_by_capital(capital, content) == by_capital, (version, capital)
            assert classify_by_sales_band(band, content) == by_sales, (version, band)
