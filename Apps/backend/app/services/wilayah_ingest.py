"""Ingest referensi wilayah Kemendagri berversi (KT-188; `Apps/data/reference/README.md`).

Perintah internal (tidak ada endpoint unggah dan tidak ada peran admin):

    uv run python -m app.services.wilayah_ingest --file <csv>

Alur:
1. SHA-256 berkas dihitung lebih dulu; checksum yang sudah ada → "sudah dimuat" tanpa penulisan.
2. CSV divalidasi menyeluruh. Semua pelanggaran dikumpulkan sebagai `(baris, kode, alasan)`;
   satu pelanggaran saja → tidak ada yang ditulis.
3. Bila lulus: dalam satu transaksi versi `WILAYAH` lama dinonaktifkan, versi baru diaktifkan, lalu
   kecamatan dan desa di-upsert per kode (nama dan versi diperbarui). Kode yang tidak ada lagi di
   berkas tetap pada versi lamanya sehingga tidak tampil (semua pembaca menyaring versi aktif) dan
   data usaha lama tidak kehilangan rujukannya. Commit oleh pemanggil.

Kolom `jenis` (Desa/Kelurahan) hanya divalidasi terhadap digit pertama kode desa dan tidak disimpan.
Log operasional hanya memuat UUID versi, jumlah, dan durasi.
"""

import argparse
import csv
import hashlib
import io
import re
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.logging_config import log_event
from app.models.wilayah import District, ReferenceVersion, Village

OFFICIAL_FILE = (
    Path(__file__).resolve().parents[3] / "data" / "reference"
    / "wilayah_toba_kepmendagri_2025.csv"
)
KIND = "WILAYAH"
VERSION_LABEL = "Kepmendagri 300.2.2-2138/2025 - Kabupaten Toba"
PUBLICATION = "Keputusan Menteri Dalam Negeri Nomor 300.2.2-2138 Tahun 2025"
SOURCE = (
    "Ekstraksi Kabupaten Toba (12.12) dari kompilasi wilayah.sql (cahya dsn, MIT) sesuai "
    "Kepmendagri 300.2.2-2138/2025; belum dicocokkan dengan lampiran resmi"
)

HEADER = ("kode_kecamatan", "nama_kecamatan", "kode_desa", "nama_desa", "jenis")
DISTRICT_PATTERN = re.compile(r"^\d{2}\.\d{2}\.\d{2}$")
VILLAGE_PATTERN = re.compile(r"^\d{2}\.\d{2}\.\d{2}\.\d{4}$")
JENIS_BY_DIGIT = {"1": "Kelurahan", "2": "Desa"}

REASONS = {
    "BERKAS_BUKAN_UTF8": "Berkas bukan teks UTF-8.",
    "BERKAS_KOSONG": "Berkas tidak berisi baris desa.",
    "HEADER_TIDAK_SESUAI": "Header harus " + ",".join(HEADER) + ".",
    "JUMLAH_KOLOM_SALAH": "Jumlah kolom harus 5.",
    "KODE_KECAMATAN_TIDAK_SAH": "Kode kecamatan harus berpola 00.00.00.",
    "KODE_DESA_TIDAK_SAH": "Kode desa harus berpola 00.00.00.0000.",
    "DESA_BUKAN_ANGGOTA_KECAMATAN": "Kode desa tidak diawali kode kecamatannya.",
    "NAMA_KOSONG": "Nama kecamatan atau desa kosong.",
    "NAMA_TIDAK_RAPI": "Nama memuat spasi di tepi atau spasi ganda.",
    "JENIS_TIDAK_SESUAI": "Jenis harus Kelurahan (kode 1xxx) atau Desa (kode 2xxx).",
    "KODE_DESA_GANDA": "Kode desa muncul lebih dari sekali.",
    "NAMA_KECAMATAN_BERBEDA": "Satu kode kecamatan memakai nama yang berbeda.",
    "KABUPATEN_BERBEDA": "Semua kecamatan harus berada dalam satu kabupaten.",
}


@dataclass(frozen=True)
class Violation:
    row: int | None
    code: str | None
    reason: str

    def describe(self) -> str:
        row = "-" if self.row is None else str(self.row)
        code = "-" if self.code is None else self.code
        return f"baris {row} | kode {code} | {self.reason}: {REASONS[self.reason]}"


@dataclass(frozen=True)
class ParsedVillage:
    code: str
    district_code: str
    name: str
    jenis: str


@dataclass(frozen=True)
class ParsedRegions:
    districts: dict[str, str]  # kode → nama, urut kemunculan
    villages: list[ParsedVillage]

    def counts(self) -> dict[str, int]:
        jenis = [v.jenis for v in self.villages]
        return {
            "KECAMATAN": len(self.districts),
            "DESA": jenis.count("Desa"),
            "KELURAHAN": jenis.count("Kelurahan"),
        }


@dataclass(frozen=True)
class IngestResult:
    status: str  # DIMUAT / SUDAH_DIMUAT
    version_id: uuid.UUID
    entry_counts: dict[str, int]
    duration_ms: int


class WilayahIngestError(Exception):
    """Ingest tidak dapat dijalankan (berkas tidak ada)."""


class WilayahIngestRejected(WilayahIngestError):
    """Berkas ditolak seluruhnya; `violations` berisi semua pelanggaran."""

    def __init__(self, violations: list[Violation]) -> None:
        super().__init__(f"Referensi wilayah ditolak: {len(violations)} pelanggaran.")
        self.violations = violations


def _tidy(name: str) -> bool:
    return name == name.strip() and "  " not in name


def validate_csv(data: bytes) -> tuple[ParsedRegions, list[Violation]]:
    """Periksa seluruh berkas; kembalikan hasil urai dan semua pelanggaran."""
    violations: list[Violation] = []
    empty = ParsedRegions({}, [])
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return empty, [Violation(None, None, "BERKAS_BUKAN_UTF8")]
    rows = list(csv.reader(io.StringIO(text.removeprefix("﻿"))))
    if not rows or tuple(rows[0]) != HEADER:
        return empty, [Violation(1, None, "HEADER_TIDAK_SESUAI")]
    if len(rows) == 1:
        return empty, [Violation(None, None, "BERKAS_KOSONG")]

    districts: dict[str, str] = {}
    villages: list[ParsedVillage] = []
    seen: set[str] = set()
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(HEADER):
            violations.append(Violation(number, None, "JUMLAH_KOLOM_SALAH"))
            continue
        district_code, district_name, village_code, village_name, jenis = row
        row_ok = True
        if not DISTRICT_PATTERN.match(district_code):
            violations.append(Violation(number, district_code, "KODE_KECAMATAN_TIDAK_SAH"))
            row_ok = False
        if not VILLAGE_PATTERN.match(village_code):
            violations.append(Violation(number, village_code, "KODE_DESA_TIDAK_SAH"))
            row_ok = False
        elif not village_code.startswith(district_code + "."):
            violations.append(Violation(number, village_code, "DESA_BUKAN_ANGGOTA_KECAMATAN"))
            row_ok = False
        for name in (district_name, village_name):
            if not name.strip():
                violations.append(Violation(number, village_code, "NAMA_KOSONG"))
                row_ok = False
            elif not _tidy(name):
                violations.append(Violation(number, village_code, "NAMA_TIDAK_RAPI"))
                row_ok = False
        if VILLAGE_PATTERN.match(village_code) and JENIS_BY_DIGIT.get(village_code[9]) != jenis:
            violations.append(Violation(number, village_code, "JENIS_TIDAK_SESUAI"))
            row_ok = False
        if village_code in seen:
            violations.append(Violation(number, village_code, "KODE_DESA_GANDA"))
            row_ok = False
        seen.add(village_code)
        if district_code in districts and districts[district_code] != district_name:
            violations.append(Violation(number, district_code, "NAMA_KECAMATAN_BERBEDA"))
            row_ok = False
        if row_ok:
            districts.setdefault(district_code, district_name)
            villages.append(ParsedVillage(village_code, district_code, village_name, jenis))

    if len({code[:5] for code in districts}) > 1:
        violations.append(Violation(None, None, "KABUPATEN_BERBEDA"))
    return ParsedRegions(districts, villages), violations


def ingest_bytes(session: Session, data: bytes, filename: str) -> IngestResult:
    """Muat referensi wilayah ke sesi (commit oleh pemanggil). Ditolak seluruhnya bila cacat."""
    start = time.perf_counter()
    sha256 = hashlib.sha256(data).hexdigest()
    existing = session.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == KIND, ReferenceVersion.source_sha256 == sha256
        )
    )
    if existing is not None:
        duration = int((time.perf_counter() - start) * 1000)
        log_event("wilayah_ingest_skipped", version_id=existing.id, duration_ms=duration)
        return IngestResult("SUDAH_DIMUAT", existing.id, dict(existing.entry_counts or {}),
                            duration)

    parsed, violations = validate_csv(data)
    if violations:
        log_event("wilayah_ingest_rejected", violations=len(violations))
        raise WilayahIngestRejected(violations)

    counts = parsed.counts()
    session.execute(
        update(ReferenceVersion)
        .where(ReferenceVersion.kind == KIND, ReferenceVersion.is_active.is_(True))
        .values(is_active=False)
    )
    session.flush()
    version = ReferenceVersion(
        id=uuid.uuid4(),
        kind=KIND,
        version_label=VERSION_LABEL,
        source=SOURCE,
        is_example=False,
        is_active=True,
        source_filename=filename,
        source_sha256=sha256,
        publication=PUBLICATION,
        entry_counts=counts,
    )
    session.add(version)
    session.flush()

    district_rows = [
        {"code": code, "name": name, "reference_version_id": version.id}
        for code, name in parsed.districts.items()
    ]
    stmt = insert(District).values(district_rows)
    session.execute(stmt.on_conflict_do_update(
        index_elements=[District.code],
        set_={"name": stmt.excluded.name,
              "reference_version_id": stmt.excluded.reference_version_id},
    ))
    village_rows = [
        {"code": v.code, "district_code": v.district_code, "name": v.name,
         "reference_version_id": version.id}
        for v in parsed.villages
    ]
    stmt = insert(Village).values(village_rows)
    session.execute(stmt.on_conflict_do_update(
        index_elements=[Village.code],
        set_={"district_code": stmt.excluded.district_code, "name": stmt.excluded.name,
              "reference_version_id": stmt.excluded.reference_version_id},
    ))
    session.flush()
    duration = int((time.perf_counter() - start) * 1000)
    log_event(
        "wilayah_ingested", version_id=version.id,
        **{f"count_{key.lower()}": n for key, n in counts.items()}, duration_ms=duration,
    )
    return IngestResult("DIMUAT", version.id, counts, duration)


def ingest_file(session: Session, path: Path) -> IngestResult:
    path = Path(path)
    if not path.is_file():
        raise WilayahIngestError("Berkas referensi wilayah tidak ditemukan.")
    return ingest_bytes(session, path.read_bytes(), path.name)


def format_counts(counts: dict[str, int]) -> str:
    return (f"{counts.get('KECAMATAN', 0)} kecamatan, {counts.get('DESA', 0)} desa, "
            f"{counts.get('KELURAHAN', 0)} kelurahan")


def main(argv: list[str] | None = None) -> None:
    from app.db import new_session

    parser = argparse.ArgumentParser(
        description="Memuat referensi wilayah Kemendagri berversi (alat internal; tanpa unggah)."
    )
    parser.add_argument("--file", required=True, type=Path, help="berkas .csv wilayah")
    args = parser.parse_args(argv)

    session = new_session()
    try:
        result = ingest_file(session, args.file)
        session.commit()
    except WilayahIngestRejected as exc:
        session.rollback()
        print(f"Gagal: referensi wilayah ditolak, {len(exc.violations)} pelanggaran. "
              "Tidak ada yang ditulis.", file=sys.stderr)
        for violation in exc.violations:
            print(f"- {violation.describe()}", file=sys.stderr)
        sys.exit(1)
    except WilayahIngestError as exc:
        session.rollback()
        print(f"Gagal: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()
    if result.status == "SUDAH_DIMUAT":
        print(f"Referensi wilayah sudah dimuat (versi {result.version_id}); tidak ada perubahan.")
    else:
        print(f"Referensi wilayah dimuat: versi {result.version_id}, "
              f"{format_counts(result.entry_counts)} ({result.duration_ms} ms).")


if __name__ == "__main__":
    main()
