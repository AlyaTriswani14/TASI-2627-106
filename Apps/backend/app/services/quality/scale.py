"""Klasifikasi skala usaha per kriteria PP 7/2021 Pasal 35 (research R13, R14; FR-023–FR-028).

Fungsi murni: nilai batas dan rentang kisaran berasal dari isi aturan berversi (`rule_versions`,
jenis `SKALA_USAHA`), bukan dari kode, sehingga nominal dapat diubah dengan versi baru (ayat 7).

- Modal (ayat 3): batas atas setiap kelompok inklusif; modal kosong → belum dapat ditentukan.
- Penjualan tahunan (ayat 5): data berupa kode kisaran. Kisaran dipetakan ke rentang rupiah
  `[bawah, atas)` (atas eksklusif, `null` = tak berbatas) dan hanya ditetapkan bila nilai terkecil
  dan terbesar yang mungkin berada di kelompok yang sama. Kisaran tidak diubah menjadi angka pasti.

Tidak ada skala tunggal (FR-025): modul ini hanya menghasilkan skala menurut modal dan menurut
penjualan secara terpisah. Kebijakan kriteria tunggal di aturan hanya dilaporkan statusnya.

Perubahan logika yang mengubah tabel emas di `tests/unit/test_scale_rules.py` wajib menaikkan
`SCALE_LOGIC_VERSION` (R14, KT-79).
"""

from collections.abc import Mapping
from typing import Any, Protocol

SCALE_LOGIC_VERSION = "skala-logika-v1"

UNDETERMINED = "BELUM_DAPAT_DITENTUKAN"
ABOVE_MEDIUM = "DI_ATAS_MENENGAH"
GROUPS = ("MIKRO", "KECIL", "MENENGAH")

SCALE_LABELS = {
    "MIKRO": "Usaha Mikro",
    "KECIL": "Usaha Kecil",
    "MENENGAH": "Usaha Menengah",
    ABOVE_MEDIUM: "Di atas kriteria Usaha Menengah",
    UNDETERMINED: "Belum dapat ditentukan",
}
REASON_LABELS = {
    "MODAL_KOSONG": "Data modal belum tersedia",
    "KISARAN_KOSONG": "Data kisaran penjualan belum tersedia",
    "KISARAN_MELINTASI_BATAS": "Kisaran penjualan melintasi batas",
    "KISARAN_TIDAK_DIKENAL": "Kode kisaran penjualan tidak dikenal",
}
LAND_BUILDING_NOTE = (
    "PP 7/2021 Pasal 35 ayat (3) mengecualikan tanah dan bangunan tempat usaha dari modal; "
    "modal yang tercatat belum dipastikan mengikuti ketentuan itu."
)

Classification = tuple[str, str | None]


class ScaleRule(Protocol):
    version_label: str
    is_example: bool
    content: Any


def _group(amount: int, upper_bounds: Mapping[str, int]) -> str:
    for group in GROUPS:
        if amount <= int(upper_bounds[group]):
            return group
    return ABOVE_MEDIUM


def classify_by_capital(capital: int | None, rule: Mapping[str, Any]) -> Classification:
    """Skala menurut modal (Pasal 35 ayat 3) dari isi aturan `SKALA_USAHA`."""
    if capital is None:
        return UNDETERMINED, "MODAL_KOSONG"
    return _group(capital, rule["capital_upper_bounds"]), None


def classify_by_sales_band(band: str | None, rule: Mapping[str, Any]) -> Classification:
    """Skala menurut penjualan tahunan (Pasal 35 ayat 5) dari kode kisaran."""
    if band is None or not str(band).strip():
        return UNDETERMINED, "KISARAN_KOSONG"
    ranges = rule["sales_band_ranges"]
    bounds = (ranges.get("bands") or {}).get(band)
    if bounds is None:
        return UNDETERMINED, "KISARAN_TIDAK_DIKENAL"
    lower, upper = int(bounds[0]), bounds[1]
    upper_bounds = rule["sales_upper_bounds"]
    lowest = _group(lower, upper_bounds)
    if upper is None:
        # Tak berbatas atas: hanya pasti bila batas bawahnya sudah di atas Usaha Menengah.
        return (ABOVE_MEDIUM, None) if lowest == ABOVE_MEDIUM else (
            UNDETERMINED, "KISARAN_MELINTASI_BATAS"
        )
    highest_value = int(upper) - 1 if ranges.get("upper_exclusive", True) else int(upper)
    if _group(highest_value, upper_bounds) != lowest:
        return UNDETERMINED, "KISARAN_MELINTASI_BATAS"
    return lowest, None


def _criterion(classification: Classification) -> dict:
    value, reason = classification
    return {
        "value": value,
        "label": SCALE_LABELS[value],
        "reason": reason,
        "reason_label": REASON_LABELS[reason] if reason else None,
    }


def single_policy_status(rule: ScaleRule) -> str:
    return ((rule.content or {}).get("single_policy") or {}).get("status", "BELUM_AKTIF")


def result_from_values(
    by_capital: Classification,
    by_sales: Classification,
    rule: ScaleRule,
    computed_at: Any = None,
) -> dict:
    """ScaleResult (contracts 002 §2): dua kriteria terpisah, versi aturan, catatan FR-028."""
    return {
        "by_capital": _criterion(by_capital),
        "by_sales": _criterion(by_sales),
        "rule_version": rule.version_label,
        "rule_is_example": bool(rule.is_example),
        "single_policy_status": single_policy_status(rule),
        "note": LAND_BUILDING_NOTE,
        "computed_at": computed_at,
    }


def scale_result(
    capital: int | None, band: str | None, rule: ScaleRule, computed_at: Any = None
) -> dict:
    """Hitung kedua kriteria lalu bentuk ScaleResult (pratinjau)."""
    return result_from_values(
        classify_by_capital(capital, rule.content),
        classify_by_sales_band(band, rule.content),
        rule,
        computed_at,
    )


def scale_columns(capital: int | None, band: str | None, rule: Any, *, computed_at: Any) -> dict:
    """Nilai kolom skala `businesses` (data-model 002 §5) untuk disimpan."""
    capital_value, capital_reason = classify_by_capital(capital, rule.content)
    sales_value, sales_reason = classify_by_sales_band(band, rule.content)
    return {
        "scale_by_capital": capital_value,
        "scale_by_capital_reason": capital_reason,
        "scale_by_sales": sales_value,
        "scale_by_sales_reason": sales_reason,
        "scale_rule_version_id": rule.id,
        "scale_logic_version": SCALE_LOGIC_VERSION,
        "scale_computed_at": computed_at,
    }
