"""Normalisasi modal deterministik `modal-v1` (research R12; spec FR-020–FR-022).

Fungsi murni tanpa akses basis data. Masukan berupa sel keluaran pembaca .xlsx (`{"t", "v"}`, R2)
atau `None`. Keluaran `(status, nilai)`:

- `OK`: sel angka bulat ≥ 0 (tanpa temuan, tafsiran 3).
- `NORMALISASI`: teks yang diubah menjadi bilangan bulat rupiah (temuan `MODAL_DINORMALISASI`).
- `KOSONG`: kosong atau tanda pisah; tidak pernah menjadi 0.
- `AMBIGU`, `NEGATIF`, `BUKAN_ANGKA`, `RUMUS_TANPA_NILAI`: baris bermasalah, nilai `None`.

Nilai ambigu tidak pernah ditebak. Tambahan di luar uraian R12 (dicatat KT-86): pecahan tiga digit
sebelum satuan (mis. `1.500rb`) dan hasil di atas batas bilangan bulat aman (`MAX_CAPITAL_IDR`)
juga `AMBIGU`.
"""

import re
from decimal import Decimal, InvalidOperation

CAPITAL_RULE_VERSION = "modal-v1"
# Sama dengan batas skema masukan fitur 001 (bilangan bulat aman JavaScript).
MAX_CAPITAL_IDR = 9_007_199_254_740_991

OK = "OK"
NORMALISASI = "NORMALISASI"
KOSONG = "KOSONG"
AMBIGU = "AMBIGU"
NEGATIF = "NEGATIF"
BUKAN_ANGKA = "BUKAN_ANGKA"
RUMUS_TANPA_NILAI = "RUMUS_TANPA_NILAI"
PROBLEM_STATUSES = frozenset({AMBIGU, NEGATIF, BUKAN_ANGKA, RUMUS_TANPA_NILAI})

_DASHES = frozenset({"-", "–", "—"})
_AMBIGUITY_MARKERS = ("sekitar", "kuranglebih", "±", "+-", "~", "s/d", "sampai", "atau")
_PREFIXES = ("rp.", "rp", "idr")
_SUFFIXES = (",-", ".-")
_UNITS = {
    "rb": 10**3,
    "ribu": 10**3,
    "jt": 10**6,
    "juta": 10**6,
    "miliar": 10**9,
    "milyar": 10**9,
}
_DIGITS = re.compile(r"\d+")
_GROUPED = re.compile(r"(\d{1,3})((?:[.,]\d{3})+)(?:([.,])(\d{2}))?")
_DECIMAL_LIKE = re.compile(r"\d+(?:[.,]\d+)+")
_WITH_UNIT = re.compile(r"(\d+)(?:[.,](\d+))?([a-z]+)")
_DASH_BETWEEN_DIGITS = re.compile(r"\d-+\d")

Result = tuple[str, int | None]


def _checked(status: str, value: int) -> Result:
    if value > MAX_CAPITAL_IDR:
        return AMBIGU, None
    return status, value


def _number_cell(raw: str) -> Result:
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return BUKAN_ANGKA, None
    if not number.is_finite():
        return BUKAN_ANGKA, None
    if number < 0:
        return NEGATIF, None
    if number != number.to_integral_value():
        return AMBIGU, None
    return _checked(OK, int(number))


def _grouped(compact: str, had_prefix: bool) -> Result | None:
    match = _GROUPED.fullmatch(compact)
    if match is None:
        return None
    head, groups, decimal_sep, decimals = match.groups()
    separators = set(groups[::4])
    if len(separators) != 1:
        return AMBIGU, None
    if decimal_sep is not None and (decimal_sep in separators or decimals != "00"):
        return AMBIGU, None
    if len(groups) == 4 and not had_prefix:
        # Satu kelompok saja ("1.500", "2,500") dapat berarti ribuan atau desimal.
        return AMBIGU, None
    return _checked(NORMALISASI, int(head + groups.replace(".", "").replace(",", "")))


def _with_unit(compact: str) -> Result | None:
    match = _WITH_UNIT.fullmatch(compact)
    if match is None:
        return None
    whole, fraction, unit = match.groups()
    if unit not in _UNITS:
        return AMBIGU, None
    if fraction is not None and len(fraction) == 3:
        return AMBIGU, None
    amount = Decimal(f"{whole}.{fraction or '0'}") * _UNITS[unit]
    if amount != amount.to_integral_value():
        return AMBIGU, None
    return _checked(NORMALISASI, int(amount))


def _text(raw: str) -> Result:
    stripped = raw.strip()
    if not stripped or stripped in _DASHES:
        return KOSONG, None
    compact = re.sub(r"\s+", "", stripped.lower())
    if any(marker in compact for marker in _AMBIGUITY_MARKERS):
        return AMBIGU, None

    had_prefix = False
    for prefix in _PREFIXES:
        if compact.startswith(prefix):
            compact = compact[len(prefix):]
            had_prefix = True
            break
    for suffix in _SUFFIXES:
        if compact.endswith(suffix):
            compact = compact[: -len(suffix)]
            break
    if not compact:
        return BUKAN_ANGKA, None
    if _DASH_BETWEEN_DIGITS.search(compact):
        return AMBIGU, None
    if compact.startswith("-") and compact[1:2].isdigit():
        return NEGATIF, None

    if _DIGITS.fullmatch(compact):
        return _checked(NORMALISASI, int(compact))
    for parse in (lambda c: _grouped(c, had_prefix), _with_unit):
        result = parse(compact)
        if result is not None:
            return result
    if _DECIMAL_LIKE.fullmatch(compact):
        return AMBIGU, None
    return BUKAN_ANGKA, None


def normalize_capital(cell: dict | None) -> Result:
    if cell is None:
        return KOSONG, None
    kind, raw = cell.get("t"), cell.get("v")
    if kind == "f":
        return RUMUS_TANPA_NILAI, None
    if raw is None:
        return KOSONG, None
    if kind == "n":
        return _number_cell(str(raw))
    if kind != "s":
        return BUKAN_ANGKA, None
    return _text(str(raw))
