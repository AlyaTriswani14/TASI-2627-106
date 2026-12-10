"""Ingest kamus KBLI 2025 berversi (fitur 003 T041; R3, KT-128, KT-147 pilihan (a), FR-001–FR-006).

Perintah internal (tidak ada endpoint unggah):

    uv run python -m app.services.standardization.kbli_ingest --file <xlsx> \
        [--actor <username staf>]

Alur:
1. Pelaku diperiksa (staf dinas aktif, atau tanpa `--actor` = alat internal).
2. SHA-256 berkas dihitung lebih dulu; checksum yang sudah ada → "sudah dimuat" tanpa penulisan.
3. Workbook dibaca openpyxl read-only dan divalidasi menyeluruh. Semua pelanggaran dikumpulkan
   sebagai `(sheet, baris, kode, alasan)`; satu pelanggaran saja → tidak ada yang ditulis.
4. Bila lulus: dalam satu transaksi versi KBLI lama dinonaktifkan, versi baru diaktifkan, dan
   seluruh `kbli_entries` disisipkan (commit oleh pemanggil).

Nol awal tidak pernah diperbaiki: sel kode harus bertipe teks. Halaman harus sel `int` nonnegatif
(bukan `bool`) atau teks digit dan disimpan sebagai teks digit (KT-147 pilihan (a)). Judul dirapikan
spasi tepinya; uraian disimpan apa adanya. Jumlah harapan 22/87/257/519/1.559 hanya dapat diubah
dari kode uji (`expected_counts`), tidak dari perintah. Log operasional hanya memuat UUID versi,
jumlah, dan durasi.
"""

import argparse
import hashlib
import io
import re
import sys
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.logging_config import log_event
from app.models.kbli import KBLI_CODE_PATTERNS, KBLI_LEVELS, KbliEntry
from app.models.users import User
from app.models.wilayah import ReferenceVersion

OFFICIAL_FILE = Path(__file__).resolve().parents[4] / "data" / "reference" / "Kamus_KBLI_2025.xlsx"
VERSION_LABEL = "KBLI 2025"
PUBLICATION = "Peraturan BPS Nomor 7 Tahun 2025, publikasi 03100.25003"
SOURCE = "Ekstraksi workbook dari PDF Peraturan BPS Nomor 7 Tahun 2025 (PDF tetap sumber resmi)"
STAFF_ROLE = "STAF_DINAS"

EXPECTED_COUNTS: dict[str, int] = {
    "KATEGORI": 22, "GOLONGAN_POKOK": 87, "GOLONGAN": 257, "SUBGOLONGAN": 519, "KELOMPOK": 1559,
}
HEADER_ROW = 7

# Header baris 7 persis seperti berkas resmi (R3).
SHEETS: dict[str, tuple[str, tuple[str, ...]]] = {
    "KATEGORI": ("Kategori", ("Kode kategori", "Nama kategori", "Hal. buku", "Hal. PDF", "Uraian")),
    "GOLONGAN_POKOK": ("Golongan Pokok", (
        "Kode 2 digit", "Nama golongan pokok", "Kategori", "Nama kategori", "Hal. buku",
        "Hal. PDF", "Uraian",
    )),
    "GOLONGAN": ("Golongan", (
        "Kode 3 digit", "Nama golongan", "Kategori", "Kode induk 2 digit", "Nama golongan pokok",
        "Hal. buku", "Hal. PDF", "Uraian",
    )),
    "SUBGOLONGAN": ("Subgolongan", (
        "Kode 4 digit", "Nama subgolongan", "Kategori", "Kode induk 3 digit", "Nama golongan",
        "Hal. buku", "Hal. PDF", "Uraian",
    )),
    "KELOMPOK": ("Kamus 5 Digit", (
        "Kode KBLI 5 digit", "Nama kelompok", "Kategori", "Nama kategori", "Kode 2 digit",
        "Nama golongan pokok", "Kode 3 digit", "Nama golongan", "Kode 4 digit",
        "Nama subgolongan", "Hal. buku", "Hal. PDF", "Uraian",
    )),
}
# Kolom kode induk per tingkat (golongan pokok memakai kolom Kategori).
PARENT_COLUMN = {
    "GOLONGAN_POKOK": "Kategori",
    "GOLONGAN": "Kode induk 2 digit",
    "SUBGOLONGAN": "Kode induk 3 digit",
    "KELOMPOK": "Kode 4 digit",
}
PARENT_LEVEL = {
    "GOLONGAN_POKOK": "KATEGORI", "GOLONGAN": "GOLONGAN_POKOK", "SUBGOLONGAN": "GOLONGAN",
    "KELOMPOK": "SUBGOLONGAN",
}
# Kolom induk redundan `Kamus 5 Digit`: (kolom kode, kolom nama, tingkat leluhur).
KELOMPOK_REDUNDANT = (
    ("Kategori", "Nama kategori", "KATEGORI"),
    ("Kode 2 digit", "Nama golongan pokok", "GOLONGAN_POKOK"),
    ("Kode 3 digit", "Nama golongan", "GOLONGAN"),
    ("Kode 4 digit", "Nama subgolongan", "SUBGOLONGAN"),
)

REASONS: dict[str, str] = {
    "BERKAS_TIDAK_TERBACA": "Berkas bukan workbook .xlsx yang dapat dibaca.",
    "SHEET_TIDAK_ADA": "Sheet wajib tidak ada.",
    "HEADER_BERBEDA": "Header baris 7 tidak sama dengan format kamus.",
    "JUMLAH_SALAH": "Jumlah entri tingkat ini tidak sama dengan nilai harapan.",
    "KODE_BUKAN_TEKS": "Sel kode bukan teks (nol awal tidak dapat dipastikan; tidak diperbaiki).",
    "FORMAT_KODE_SALAH": "Format kode tidak sesuai tingkat.",
    "KODE_GANDA": "Kode muncul lebih dari sekali pada tingkat ini.",
    "JUDUL_KOSONG": "Judul kosong.",
    "URAIAN_BUKAN_TEKS": "Uraian bukan teks.",
    "HALAMAN_TIDAK_SAH": "Halaman buku/PDF bukan bilangan bulat nonnegatif.",
    "INDUK_TIDAK_ADA": "Kode induk tidak ada pada tingkat di atasnya.",
    "KODE_TIDAK_DIAWALI_INDUK": "Kode tidak diawali kode induknya.",
    "KATEGORI_TIDAK_COCOK": "Kolom Kategori tidak cocok dengan kategori induk.",
    "KOLOM_INDUK_TIDAK_KONSISTEN": "Kolom induk redundan tidak konsisten dengan hierarki.",
}


@dataclass(frozen=True)
class Violation:
    sheet: str
    row: int | None
    code: str | None
    reason: str

    def describe(self) -> str:
        row = "-" if self.row is None else str(self.row)
        code = "-" if self.code is None else self.code
        return f"{self.sheet} | baris {row} | kode {code} | {self.reason}: {REASONS[self.reason]}"


@dataclass(frozen=True)
class ParsedEntry:
    level: str
    code: str
    title: str
    description: str
    parent_code: str | None
    category_code: str
    book_page: str
    pdf_page: str
    source_sheet: str
    source_row: int


@dataclass(frozen=True)
class IngestResult:
    status: str  # DIMUAT / SUDAH_DIMUAT
    version_id: uuid.UUID
    entry_counts: dict[str, int]
    duration_ms: int


class KbliIngestError(Exception):
    """Ingest tidak dapat dijalankan (pelaku tidak sah, berkas tidak ada)."""


class KbliIngestRejected(KbliIngestError):
    """Berkas ditolak seluruhnya; `violations` berisi semua pelanggaran."""

    def __init__(self, violations: list[Violation]) -> None:
        super().__init__(f"Kamus ditolak: {len(violations)} pelanggaran.")
        self.violations = violations


@dataclass
class _Row:
    level: str
    sheet: str
    number: int
    values: dict[str, Any]
    code: str | None  # None bila sel kode tidak sah


def _code_repr(value: Any) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) else str(value)


def _page(value: Any) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value) if value >= 0 else None
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        return value
    return None


def _same_name(a: Any, b: Any) -> bool:
    return isinstance(a, str) and isinstance(b, str) and a.strip() == b.strip()


def _read_rows(data: bytes, violations: list[Violation]) -> dict[str, list[_Row]]:
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError, ValueError) as exc:
        raise KbliIngestRejected(
            [Violation(sheet="-", row=None, code=None, reason="BERKAS_TIDAK_TERBACA")]
        ) from exc
    rows: dict[str, list[_Row]] = {}
    try:
        for level in KBLI_LEVELS:
            sheet, headers = SHEETS[level]
            if sheet not in workbook.sheetnames:
                violations.append(Violation(sheet, None, None, "SHEET_TIDAK_ADA"))
                continue
            ws = workbook[sheet]
            header_cells = next(
                ws.iter_rows(min_row=HEADER_ROW, max_row=HEADER_ROW, values_only=True), ()
            )
            header = tuple(header_cells[: len(headers)])
            extra = [v for v in header_cells[len(headers):] if v is not None]
            if header != headers or extra:
                violations.append(Violation(sheet, HEADER_ROW, None, "HEADER_BERBEDA"))
                continue
            level_rows: list[_Row] = []
            for number, cells in enumerate(
                ws.iter_rows(min_row=HEADER_ROW + 1, values_only=True), start=HEADER_ROW + 1
            ):
                if all(v is None for v in cells):
                    continue
                values = dict(zip(headers, tuple(cells) + (None,) * len(headers), strict=False))
                level_rows.append(_Row(level, sheet, number, values, None))
            rows[level] = level_rows
    finally:
        workbook.close()
    return rows


def validate_workbook(
    data: bytes, *, expected_counts: dict[str, int] = EXPECTED_COUNTS
) -> tuple[list[ParsedEntry], list[Violation]]:
    """Validasi menyeluruh tanpa basis data. Entri hanya sah dipakai bila pelanggaran kosong."""
    violations: list[Violation] = []
    rows = _read_rows(data, violations)

    # 1. Jumlah, format kode, kode ganda, judul, uraian, dan halaman per baris.
    codes: dict[str, dict[str, _Row]] = {level: {} for level in KBLI_LEVELS}
    for level, level_rows in rows.items():
        sheet = SHEETS[level][0]
        if len(level_rows) != expected_counts[level]:
            violations.append(Violation(sheet, None, None, "JUMLAH_SALAH"))
        code_header = SHEETS[level][1][0]
        title_header = SHEETS[level][1][1]
        for row in level_rows:
            raw = row.values[code_header]
            shown = _code_repr(raw)
            if not isinstance(raw, str):
                violations.append(Violation(sheet, row.number, shown, "KODE_BUKAN_TEKS"))
            elif not re.fullmatch(KBLI_CODE_PATTERNS[level], raw):
                violations.append(Violation(sheet, row.number, shown, "FORMAT_KODE_SALAH"))
            elif raw in codes[level]:
                violations.append(Violation(sheet, row.number, raw, "KODE_GANDA"))
            else:
                row.code = raw
                codes[level][raw] = row
            title = row.values[title_header]
            if not isinstance(title, str) or not title.strip():
                violations.append(Violation(sheet, row.number, shown, "JUDUL_KOSONG"))
            description = row.values["Uraian"]
            if description is not None and not isinstance(description, str):
                violations.append(Violation(sheet, row.number, shown, "URAIAN_BUKAN_TEKS"))
            for header in ("Hal. buku", "Hal. PDF"):
                if _page(row.values[header]) is None:
                    violations.append(Violation(sheet, row.number, shown, "HALAMAN_TIDAK_SAH"))
                    break

    # 2. Induk, awalan kode, dan kategori (urut dari atas agar kategori induk sudah diketahui).
    category_of: dict[str, str] = {code: code for code in codes["KATEGORI"]}
    for level in KBLI_LEVELS[1:]:
        sheet = SHEETS[level][0]
        parent_level = PARENT_LEVEL[level]
        for code, row in codes[level].items():
            parent = row.values[PARENT_COLUMN[level]]
            if not isinstance(parent, str) or parent not in codes[parent_level]:
                violations.append(Violation(sheet, row.number, code, "INDUK_TIDAK_ADA"))
                continue
            if level != "GOLONGAN_POKOK" and not code.startswith(parent):
                violations.append(Violation(sheet, row.number, code, "KODE_TIDAK_DIAWALI_INDUK"))
            category = category_of.get(parent)
            if category is None:
                continue  # induk sendiri tidak sah; pelanggarannya sudah tercatat
            category_of[code] = category
            if level != "GOLONGAN_POKOK" and row.values["Kategori"] != category:
                violations.append(Violation(sheet, row.number, code, "KATEGORI_TIDAK_COCOK"))

    # 3. Kolom induk redundan `Kamus 5 Digit` (kode dan nama leluhur).
    parent_of = {
        code: row.values[PARENT_COLUMN[level]]
        for level in KBLI_LEVELS[1:] for code, row in codes[level].items()
    }
    for code, row in codes["KELOMPOK"].items():
        ancestors: dict[str, str] = {}
        current = parent_of.get(code)
        for level in ("SUBGOLONGAN", "GOLONGAN", "GOLONGAN_POKOK", "KATEGORI"):
            if not isinstance(current, str) or current not in codes[level]:
                break
            ancestors[level] = current
            current = parent_of.get(current)
        if len(ancestors) != 4:
            continue  # induk tidak ada; sudah tercatat
        for code_col, name_col, level in KELOMPOK_REDUNDANT:
            ancestor_row = codes[level][ancestors[level]]
            ancestor_title = ancestor_row.values[SHEETS[level][1][1]]
            if row.values[code_col] != ancestors[level] or not _same_name(
                row.values[name_col], ancestor_title
            ):
                violations.append(
                    Violation("Kamus 5 Digit", row.number, code, "KOLOM_INDUK_TIDAK_KONSISTEN")
                )
                break

    entries: list[ParsedEntry] = []
    for level in KBLI_LEVELS:
        for code, row in codes[level].items():
            headers = SHEETS[level][1]
            title = row.values[headers[1]]
            book = _page(row.values["Hal. buku"])
            pdf = _page(row.values["Hal. PDF"])
            if not isinstance(title, str) or not title.strip() or book is None or pdf is None:
                continue
            entries.append(ParsedEntry(
                level=level,
                code=code,
                title=title.strip(),
                description=row.values["Uraian"] or "",
                parent_code=None if level == "KATEGORI" else row.values[PARENT_COLUMN[level]],
                category_code=category_of.get(code, code),
                book_page=book,
                pdf_page=pdf,
                source_sheet=row.sheet,
                source_row=row.number,
            ))
    return entries, violations


def _resolve_actor(session: Session, actor_username: str | None) -> uuid.UUID | None:
    if actor_username is None:
        return None
    user = session.scalar(select(User).where(User.username == actor_username))
    if user is None or not user.is_active or user.role != STAFF_ROLE:
        raise KbliIngestError("--actor harus akun staf dinas yang aktif.")
    return user.id


def _counts(entries: list[ParsedEntry]) -> dict[str, int]:
    counts = dict.fromkeys(KBLI_LEVELS, 0)
    for entry in entries:
        counts[entry.level] += 1
    return counts


def ingest_bytes(
    session: Session,
    data: bytes,
    filename: str,
    *,
    actor_username: str | None = None,
    expected_counts: dict[str, int] = EXPECTED_COUNTS,
) -> IngestResult:
    """Muat kamus ke sesi (commit oleh pemanggil). Ditolak seluruhnya bila ada pelanggaran."""
    start = time.perf_counter()
    actor_id = _resolve_actor(session, actor_username)
    sha256 = hashlib.sha256(data).hexdigest()
    existing = session.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.source_sha256 == sha256
        )
    )
    if existing is not None:
        duration = int((time.perf_counter() - start) * 1000)
        log_event("kbli_ingest_skipped", version_id=existing.id, duration_ms=duration)
        return IngestResult("SUDAH_DIMUAT", existing.id, dict(existing.entry_counts), duration)

    entries, violations = validate_workbook(data, expected_counts=expected_counts)
    if violations:
        log_event("kbli_ingest_rejected", violations=len(violations))
        raise KbliIngestRejected(violations)

    counts = _counts(entries)
    session.execute(
        update(ReferenceVersion)
        .where(ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True))
        .values(is_active=False)
    )
    session.flush()
    version = ReferenceVersion(
        id=uuid.uuid4(),
        kind="KBLI",
        version_label=VERSION_LABEL,
        source=SOURCE,
        is_example=False,
        is_active=True,
        source_filename=filename,
        source_sha256=sha256,
        publication=PUBLICATION,
        entry_counts=counts,
        loaded_by=actor_id,
        pdf_match_status="BELUM_DICOCOKKAN",
    )
    session.add(version)
    session.flush()
    session.execute(
        insert(KbliEntry),
        [
            {
                "id": uuid.uuid4(),
                "version_id": version.id,
                "level": e.level,
                "code": e.code,
                "title": e.title,
                "description": e.description,
                "parent_code": e.parent_code,
                "category_code": e.category_code,
                "book_page": e.book_page,
                "pdf_page": e.pdf_page,
                "source_sheet": e.source_sheet,
                "source_row": e.source_row,
            }
            for e in entries
        ],
    )
    session.flush()
    duration = int((time.perf_counter() - start) * 1000)
    log_event(
        "kbli_ingested", version_id=version.id,
        **{f"count_{level.lower()}": n for level, n in counts.items()}, duration_ms=duration,
    )
    return IngestResult("DIMUAT", version.id, counts, duration)


def ingest_file(
    session: Session, path: Path, *, actor_username: str | None = None
) -> IngestResult:
    path = Path(path)
    if not path.is_file():
        raise KbliIngestError("Berkas kamus tidak ditemukan.")
    return ingest_bytes(session, path.read_bytes(), path.name, actor_username=actor_username)


def format_counts(counts: dict[str, int]) -> str:
    return "/".join(str(counts[level]) for level in KBLI_LEVELS)


def main(argv: list[str] | None = None) -> None:
    from app.db import new_session

    parser = argparse.ArgumentParser(
        description="Memuat kamus KBLI 2025 berversi (alat internal; tidak ada endpoint unggah)."
    )
    parser.add_argument("--file", required=True, type=Path, help="berkas .xlsx kamus")
    parser.add_argument("--actor", default=None, help="username staf dinas pemuat (opsional)")
    args = parser.parse_args(argv)

    session = new_session()
    try:
        result = ingest_file(session, args.file, actor_username=args.actor)
        session.commit()
    except KbliIngestRejected as exc:
        session.rollback()
        print(f"Gagal: kamus ditolak, {len(exc.violations)} pelanggaran. Tidak ada yang ditulis.",
              file=sys.stderr)
        for violation in exc.violations:
            print(f"- {violation.describe()}", file=sys.stderr)
        sys.exit(1)
    except KbliIngestError as exc:
        session.rollback()
        print(f"Gagal: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()
    if result.status == "SUDAH_DIMUAT":
        print(f"Kamus sudah dimuat (versi {result.version_id}); tidak ada perubahan.")
    else:
        print(
            f"Kamus KBLI dimuat: versi {result.version_id}, jumlah per tingkat "
            f"{format_counts(result.entry_counts)}, status PDF BELUM_DICOCOKKAN "
            f"({result.duration_ms} ms)."
        )


if __name__ == "__main__":
    main()
