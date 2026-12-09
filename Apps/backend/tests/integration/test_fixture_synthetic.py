"""Fixture impor di `Apps/data/synthetic/` sama dengan keluaran pembangun dan sepenuhnya sintetis
(FR-032, SC-011, research R22; T028)."""

import io
import json
from pathlib import Path

import openpyxl
import pytest

from tests.fixtures import xlsx_builder as builder

SYNTHETIC_DIR = Path(__file__).resolve().parents[3] / "data" / "synthetic"


def _cells(data: bytes, *, data_only: bool) -> dict[str, dict[str, object]]:
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=data_only)
    result: dict[str, dict[str, object]] = {}
    for ws in wb.worksheets:
        result[f"{ws.title}:{ws.sheet_state}"] = {
            cell.coordinate: cell.value
            for row in ws.iter_rows()
            for cell in row
            if cell.value is not None
        }
    return result


@pytest.mark.parametrize(
    ("name", "build"),
    [
        (builder.MIXED_FILE, lambda: builder.build_mixed()[0]),
        (builder.HUNDRED_FILE, builder.build_hundred),
    ],
)
def test_stored_file_matches_builder(name: str, build) -> None:
    stored = (SYNTHETIC_DIR / name).read_bytes()
    fresh = build()
    for data_only in (False, True):
        assert _cells(stored, data_only=data_only) == _cells(fresh, data_only=data_only)


def test_stored_key_matches_builder() -> None:
    stored = json.loads((SYNTHETIC_DIR / builder.MIXED_KEY_FILE).read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(builder.build_mixed()[1]))


def test_only_builder_xlsx_files_in_synthetic_dir() -> None:
    xlsx = sorted(p.name for p in SYNTHETIC_DIR.glob("*.xlsx"))
    assert xlsx == sorted([builder.MIXED_FILE, builder.HUNDRED_FILE])


def _column_values(data: bytes, sheet: str, column: str, first_row: int) -> list[str]:
    ws = openpyxl.load_workbook(io.BytesIO(data))[sheet]
    return [
        str(ws[f"{column}{row}"].value)
        for row in range(first_row, ws.max_row + 1)
        if ws[f"{column}{row}"].value is not None
    ]


@pytest.mark.parametrize(
    ("name", "first_row"),
    [(builder.MIXED_FILE, builder.MIXED_HEADER_ROW + 1), (builder.HUNDRED_FILE, 2)],
)
def test_identities_and_regions_are_synthetic(name: str, first_row: int) -> None:
    data = (SYNTHETIC_DIR / name).read_bytes()
    regions = {" ".join(n.split()).lower() for n in builder.REGION_NAMES}
    for value in _column_values(data, "Data", "E", first_row):
        normalized = " ".join(value.split()).lower()
        # Satu-satunya desa di luar referensi contoh adalah "Desa Contoh Z" (kasus tak dikenal).
        assert normalized in regions or normalized == "desa contoh z", value
    for value in _column_values(data, "Data", "F", first_row):
        assert " ".join(value.split()).lower() in regions, value
    for value in _column_values(data, "Data", "C", first_row):
        # NIK berawalan 0999; versi angka/notasi ilmiah kehilangan nol awal.
        assert value.startswith(("0999", "999", "9.99")), value
    for value in _column_values(data, "Data", "B", first_row):
        assert value.lower().startswith("pengusaha contoh") or value == "JUMLAH", value
    for value in _column_values(data, "Data", "J", first_row):
        assert value.startswith(("0800", "800")), value
