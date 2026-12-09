"""Pembaca .xlsx yang aman (research R1–R3; FR-001–FR-002; T036).

Urutan: pemeriksaan bytes tanpa openpyxl (tanda tangan OLE, ZIP sah, `xl/workbook.xml`, entri
terenkripsi, total tak terkompresi, rasio kompresi), lalu dua kali baca openpyxl mode read-only
(`data_only` False untuk mengenali rumus, True untuk nilai tersimpannya). openpyxl memakai
defusedxml bila terpasang, sehingga entitas XML berbahaya ditolak.

Sel disimpan sebagai `{"t", "v"}` (R2): `s` teks apa adanya, `n` angka sebagai teks tanpa
pembulatan, `b` `TRUE`/`FALSE`, `d` tanggal ISO, `e` kode galat, `f` rumus tanpa nilai tersimpan
(`v` null). Rumus dengan nilai tersimpan dicatat sebagai nilai itu. Sel kosong dan teks yang hanya
berisi spasi tidak dicatat (berkas asli tetap tersimpan utuh di `import_source_files`).

Pesan galat pustaka tidak pernah diteruskan: penolakan hanya membawa kode `reason`.
Jumlah baris dihitung dengan iterasi (dimensi tersimpan di berkas diabaikan).
"""

import io
import warnings
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter

from app.models.imports import MAX_FILE_BYTES

MAX_DATA_ROWS = 5000
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
# Rasio hanya diperiksa untuk entri besar; XML kecil yang berulang wajar terkompresi tinggi.
RATIO_MIN_ENTRY_BYTES = 1024 * 1024
OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
UNNAMED_COLUMN = "Kolom tanpa nama ({key})"

REJECT_REASONS = (
    "BUKAN_XLSX", "RUSAK", "TERLINDUNGI_ATAU_XLS", "TIDAK_AMAN", "TANPA_DATA",
    "TERLALU_BANYAK_BARIS",
)


class FileRejected(Exception):
    """Berkas ditolak; `str(exc)` hanya kode alasan."""

    def __init__(self, reason: str) -> None:
        assert reason in REJECT_REASONS
        self.reason = reason
        super().__init__(reason)


Cell = dict  # {"t": str, "v": str | None}


@dataclass
class Sheet:
    name: str
    hidden: bool
    rows: dict[int, dict[str, Cell]] = field(default_factory=dict)

    @property
    def row_count(self) -> int:
        return len(self.rows)


@dataclass
class ParsedWorkbook:
    sheets: list[Sheet]

    def sheet(self, name: str) -> Sheet:
        for sheet in self.sheets:
            if sheet.name == name:
                return sheet
        raise KeyError(name)


def _check_bytes(data: bytes) -> None:
    if len(data) > MAX_FILE_BYTES:
        raise FileRejected("TIDAK_AMAN")
    if data[:8] == OLE_SIGNATURE:
        # Berkas .xls lama atau .xlsx terenkripsi (keduanya berwadah OLE).
        raise FileRejected("TERLINDUNGI_ATAU_XLS")
    if not data.startswith(b"PK"):
        raise FileRejected("BUKAN_XLSX")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError):
        raise FileRejected("RUSAK") from None
    if "xl/workbook.xml" not in {info.filename for info in infos}:
        raise FileRejected("BUKAN_XLSX")
    total = 0
    for info in infos:
        if info.flag_bits & 0x1:
            raise FileRejected("TERLINDUNGI_ATAU_XLS")
        total += info.file_size
        if (
            info.file_size > RATIO_MIN_ENTRY_BYTES
            and info.file_size > MAX_COMPRESSION_RATIO * max(info.compress_size, 1)
        ):
            raise FileRejected("TIDAK_AMAN")
    if total > MAX_UNCOMPRESSED_BYTES:
        raise FileRejected("TIDAK_AMAN")


def _number_text(value: int | float) -> str:
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value) if isinstance(value, float) else str(value)


def _convert(value: object) -> Cell | None:
    """Nilai Python dari openpyxl → sel `{"t", "v"}`; None bila kosong."""
    if value is None:
        return None
    if isinstance(value, bool):
        return {"t": "b", "v": "TRUE" if value else "FALSE"}
    if isinstance(value, (int, float)):
        return {"t": "n", "v": _number_text(value)}
    if isinstance(value, (datetime, date, time)):
        return {"t": "d", "v": value.isoformat()}
    text = str(value)
    if not text.strip():
        return None
    return {"t": "s", "v": text}


def _cells(ws) -> dict[tuple[int, int], tuple[str, object]]:
    """{(baris, kolom): (data_type, nilai)} untuk sel berisi; berhenti bila baris melebihi batas."""
    ws.reset_dimensions()
    result: dict[tuple[int, int], tuple[str, object]] = {}
    non_empty_rows: set[int] = set()
    for row in ws.iter_rows():
        for cell in row:
            value = getattr(cell, "value", None)
            if value is None or not hasattr(cell, "row"):
                continue
            result[(cell.row, cell.column)] = (cell.data_type, value)
            non_empty_rows.add(cell.row)
        if len(non_empty_rows) > MAX_DATA_ROWS + 1:
            raise FileRejected("TERLALU_BANYAK_BARIS")
    return result


def _sheet(name: str, hidden: bool, formulas: dict, values: dict) -> Sheet:
    sheet = Sheet(name=name, hidden=hidden)
    for (row, column), (data_type, raw) in sorted(formulas.items()):
        if data_type == "f":
            cached = values.get((row, column))
            cell = _convert(cached[1]) if cached is not None else None
            if cell is None:
                cell = {"t": "f", "v": None}
        elif data_type == "e":
            cell = {"t": "e", "v": str(raw)}
        else:
            cell = _convert(raw)
        if cell is not None:
            sheet.rows.setdefault(row, {})[get_column_letter(column)] = cell
    return sheet


def read_workbook(data: bytes) -> ParsedWorkbook:
    """Baca seluruh sheet; `FileRejected` bila berkas tidak dapat atau tidak aman dibaca."""
    _check_bytes(data)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with_formulas = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
            with_values = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            sheets = []
            for ws_f, ws_v in zip(with_formulas.worksheets, with_values.worksheets, strict=True):
                hidden = getattr(ws_f, "sheet_state", "visible") != "visible"
                sheets.append(_sheet(ws_f.title, hidden, _cells(ws_f), _cells(ws_v)))
            with_formulas.close()
            with_values.close()
    except FileRejected:
        raise
    except Exception as exc:  # noqa: BLE001 - pesan pustaka tidak pernah diteruskan
        if type(exc).__module__.startswith("defusedxml"):
            raise FileRejected("TIDAK_AMAN") from None
        raise FileRejected("RUSAK") from None
    return ParsedWorkbook(sheets=sheets)


def sheet_summaries(workbook: ParsedWorkbook) -> list[dict]:
    if not any(sheet.row_count for sheet in workbook.sheets):
        raise FileRejected("TANPA_DATA")
    return [
        {"name": s.name, "hidden": s.hidden, "row_count": s.row_count} for s in workbook.sheets
    ]


def inspect_workbook(data: bytes) -> list[dict]:
    """Daftar sheet `[{"name", "hidden", "row_count"}]` atau `FileRejected`."""
    return sheet_summaries(read_workbook(data))


def _header_text(cell: Cell | None) -> str | None:
    if cell is None or cell.get("v") is None:
        return None
    text = str(cell["v"]).strip()
    return text or None


def header_columns(sheet: Sheet, header_row: int) -> list[dict]:
    """Kolom berhuruf dari baris header dan baris data di bawahnya, urut kolom."""
    keys: set[str] = set(sheet.rows.get(header_row, {}))
    for number, cells in sheet.rows.items():
        if number > header_row:
            keys.update(cells)
    header = sheet.rows.get(header_row, {})
    columns = []
    for key in sorted(keys, key=column_index_from_string):
        text = _header_text(header.get(key))
        columns.append(
            {"key": key, "header": text, "label": text or UNNAMED_COLUMN.format(key=key)}
        )
    return columns


def data_rows(sheet: Sheet, header_row: int) -> tuple[list[tuple[int, dict[str, Cell]]], int]:
    """Baris tidak kosong di bawah header beserta jumlah baris kosong yang dilewati."""
    numbers = sorted(n for n in sheet.rows if n > header_row)
    if not numbers:
        return [], 0
    skipped = (numbers[-1] - header_row) - len(numbers)
    return [(n, dict(sheet.rows[n])) for n in numbers], skipped
