"""Pembaca .xlsx aman (research R1–R3; T029).

Semua berkas dibuat oleh pembangun sintetis atau langsung dengan openpyxl di memori.
"""

import io
from datetime import date

import pytest
from openpyxl import Workbook

from app.services.imports.xlsx_reader import (
    MAX_DATA_ROWS,
    FileRejected,
    data_rows,
    header_columns,
    inspect_workbook,
    read_workbook,
)
from tests.fixtures import xlsx_builder as builder


def _save(wb: Workbook) -> bytes:
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("name", sorted(builder.build_rejects()))
def test_reject_files_with_exact_reason(name: str) -> None:
    data, reason = builder.build_rejects()[name]
    with pytest.raises(FileRejected) as excinfo:
        inspect_workbook(data)
    assert excinfo.value.reason == reason
    # Pesan galat pustaka tidak pernah diteruskan.
    assert str(excinfo.value) == reason


def test_workbook_without_data_rejected() -> None:
    with pytest.raises(FileRejected) as excinfo:
        inspect_workbook(builder.build_empty())
    assert excinfo.value.reason == "TANPA_DATA"


def test_too_many_rows_rejected_by_iteration() -> None:
    accepted = inspect_workbook(builder.build_rows(MAX_DATA_ROWS))
    assert accepted[0]["row_count"] == MAX_DATA_ROWS + 1  # termasuk baris header
    with pytest.raises(FileRejected) as excinfo:
        inspect_workbook(builder.build_rows(MAX_DATA_ROWS + 1))
    assert excinfo.value.reason == "TERLALU_BANYAK_BARIS"


def test_sheets_with_hidden_flag_and_counted_rows() -> None:
    data, _ = builder.build_mixed()
    assert inspect_workbook(data) == [
        {"name": "Data", "hidden": False, "row_count": 22},
        {"name": "Arsip", "hidden": True, "row_count": 3},
    ]


def test_row_count_ignores_stored_dimension() -> None:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "No"
    ws["A2"] = 1
    data = _save(wb)
    # Dimensi palsu di XML tidak dipakai; jumlah baris dihitung dengan iterasi.
    data = data.replace(b'<dimension ref="A1:A2"/>', b'<dimension ref="A1:Z9999"/>')
    assert inspect_workbook(data)[0]["row_count"] == 2


def test_cell_types_and_values() -> None:
    data, _ = builder.build_mixed()
    sheet = read_workbook(data).sheet("Data")
    assert sheet.rows[4]["I"] == {"t": "n", "v": "2500000"}
    assert sheet.rows[4]["C"] == {"t": "s", "v": "0999010101900101"}  # nol awal utuh
    assert sheet.rows[5]["C"] == {"t": "n", "v": "999010101910002"}
    assert sheet.rows[6]["C"] == {"t": "s", "v": "9.99010101910003E+14"}
    assert sheet.rows[8]["I"] == {"t": "n", "v": "-1"}
    assert sheet.rows[12]["I"] == {"t": "f", "v": None}  # rumus tanpa nilai tersimpan
    assert sheet.rows[13]["I"] == {"t": "n", "v": "750000"}  # nilai tersimpan rumus
    assert sheet.rows[22]["K"] == {"t": "d", "v": "2026-01-15T00:00:00"}


def test_numbers_not_rounded_and_other_types() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["a", "b", "c", "d", "e"])
    ws.append([2500000.5, 0.1, True, date(2026, 2, 3), 12])
    ws["F2"] = "#DIV/0!"
    ws["F2"].data_type = "e"
    sheet = read_workbook(_save(wb)).sheet("Sheet")
    assert sheet.rows[2]["A"] == {"t": "n", "v": "2500000.5"}
    assert sheet.rows[2]["B"] == {"t": "n", "v": "0.1"}
    assert sheet.rows[2]["C"] == {"t": "b", "v": "TRUE"}
    assert sheet.rows[2]["D"] == {"t": "d", "v": "2026-02-03T00:00:00"}
    assert sheet.rows[2]["E"] == {"t": "n", "v": "12"}
    assert sheet.rows[2]["F"] == {"t": "e", "v": "#DIV/0!"}


def test_header_columns_with_unnamed_and_merged() -> None:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "Identitas"
    ws.merge_cells("A1:B1")
    ws["C1"] = "  Modal  "
    ws["A2"] = "x"
    ws["B2"] = "y"
    ws["D2"] = "z"
    sheet = read_workbook(_save(wb)).sheet("Sheet")
    assert header_columns(sheet, 1) == [
        {"key": "A", "header": "Identitas", "label": "Identitas"},
        {"key": "B", "header": None, "label": "Kolom tanpa nama (B)"},
        {"key": "C", "header": "Modal", "label": "Modal"},
        {"key": "D", "header": None, "label": "Kolom tanpa nama (D)"},
    ]


def test_mixed_header_and_data_rows() -> None:
    data, key = builder.build_mixed()
    sheet = read_workbook(data).sheet("Data")
    columns = header_columns(sheet, key["header_row"])
    assert [c["key"] for c in columns] == list("ABCDEFGHIJKL")
    assert columns[1]["label"] == "NAMA PENGUSAHA"
    assert columns[11]["label"] == "Kolom tanpa nama (L)"
    rows, skipped = data_rows(sheet, key["header_row"])
    assert [number for number, _ in rows] == sorted(int(n) for n in key["rows"])
    assert skipped == key["skipped_blank"] == 1


def test_header_row_beyond_last_row_gives_no_rows() -> None:
    data, _ = builder.build_mixed()
    sheet = read_workbook(data).sheet("Data")
    assert data_rows(sheet, 500) == ([], 0)
