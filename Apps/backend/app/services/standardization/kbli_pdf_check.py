"""Pencocokan sampel kamus terhadap PDF resmi (fitur 003 T042; R4, KT-129, FR-005, data-model §3).

Dua subperintah internal:

    uv run python -m app.services.standardization.kbli_pdf_check sample --seed <n> --out <json>
    uv run python -m app.services.standardization.kbli_pdf_check record --file <json> \
        --checker <username staf>

- `sample` memilih 5 kategori, 5 golongan pokok, 5 golongan, 5 subgolongan, dan 10 kelompok dari
  versi KBLI aktif (`random.Random(seed)` atas kode terurut) dan menulis lembar periksa berisi kode,
  tingkat, halaman PDF, dan isian kosong. Lembar hanya boleh ditulis ke `Apps/data/reference-local/`
  (diabaikan Git) karena setelah diisi memuat nama pemeriksa.
- `record` memvalidasi lembar (versi dan checksum sama, sampel lengkap persis sesuai benih, semua
  isian boolean terisi), lalu menyimpan `kbli_pdf_checks` + item dalam satu transaksi. Versi menjadi
  `DICOCOKKAN` hanya bila semua item sesuai; bila ada yang tidak sesuai hasilnya `TIDAK_SESUAI` dan
  versi tetap `BELUM_DICOCOKKAN`.

Pemeriksaan dilakukan manusia terhadap PDF di `Referensi/`; agen dan LLM tidak mengisi lembar (R4).
"""

import argparse
import json
import random
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.kbli import KBLI_LEVELS, KbliEntry, KbliPdfCheck, KbliPdfCheckItem
from app.models.users import User
from app.models.wilayah import ReferenceVersion

REFERENCE_LOCAL_DIR = Path(__file__).resolve().parents[4] / "data" / "reference-local"
SHEET_FORMAT = "lembar-periksa-kbli-v1"
SAMPLE_SIZES = {"KATEGORI": 5, "GOLONGAN_POKOK": 5, "GOLONGAN": 5, "SUBGOLONGAN": 5, "KELOMPOK": 10}
FILL_KEYS = ("judul_sesuai", "uraian_sesuai", "cakupan_pengecualian_sesuai")
ITEM_KEYS = frozenset({"level", "code", "pdf_page", *FILL_KEYS, "catatan"})
SHEET_KEYS = frozenset({"format", "version_id", "source_sha256", "sample_seed", "items"})
STAFF_ROLE = "STAF_DINAS"


class PdfCheckError(Exception):
    """Lembar atau perintah tidak sah; `errors` berisi semua alasan."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class SheetItem:
    level: str
    code: str
    title_ok: bool
    description_ok: bool
    scope_notes_ok: bool
    note: str | None


@dataclass(frozen=True)
class ParsedSheet:
    seed: int
    items: list[SheetItem]
    item_counts: dict[str, int]


def select_sample(codes_by_level: dict[str, list[str]], seed: int) -> list[tuple[str, str]]:
    """Sampel terstrata deterministik: kode diurutkan lebih dulu agar stabil untuk benih sama."""
    rng = random.Random(seed)
    sample: list[tuple[str, str]] = []
    for level in KBLI_LEVELS:
        codes = sorted(codes_by_level[level])
        sample.extend((level, code) for code in sorted(rng.sample(codes, SAMPLE_SIZES[level])))
    return sample


def build_sheet(
    version_id: uuid.UUID,
    source_sha256: str,
    seed: int,
    codes_by_level: dict[str, list[str]],
    pdf_pages: dict[str, str],
) -> dict:
    return {
        "format": SHEET_FORMAT,
        "version_id": str(version_id),
        "source_sha256": source_sha256,
        "sample_seed": seed,
        "items": [
            {"level": level, "code": code, "pdf_page": pdf_pages[code],
             **dict.fromkeys(FILL_KEYS), "catatan": None}
            for level, code in select_sample(codes_by_level, seed)
        ],
    }


def parse_sheet(
    sheet: object,
    *,
    version_id: uuid.UUID,
    source_sha256: str,
    codes_by_level: dict[str, list[str]],
) -> ParsedSheet:
    """Validasi lembar terisi terhadap versi aktif. Semua alasan dikumpulkan."""
    if not isinstance(sheet, dict) or set(sheet) != SHEET_KEYS:
        raise PdfCheckError(["Struktur lembar periksa tidak dikenal."])
    errors: list[str] = []
    if sheet["format"] != SHEET_FORMAT:
        errors.append("Format lembar periksa tidak dikenal.")
    if sheet["version_id"] != str(version_id) or sheet["source_sha256"] != source_sha256:
        errors.append("Lembar berasal dari versi kamus lain.")
    seed = sheet["sample_seed"]
    items_raw = sheet["items"]
    if isinstance(seed, bool) or not isinstance(seed, int) or not isinstance(items_raw, list):
        raise PdfCheckError([*errors, "Benih atau daftar item tidak sah."])

    items: list[SheetItem] = []
    for index, raw in enumerate(items_raw, start=1):
        if not isinstance(raw, dict) or set(raw) != ITEM_KEYS:
            errors.append(f"Item {index}: struktur tidak dikenal.")
            continue
        fills = [raw[key] for key in FILL_KEYS]
        if not all(isinstance(value, bool) for value in fills):
            errors.append(f"Item {index} ({raw['code']}): isian sesuai/tidak sesuai belum lengkap.")
            continue
        note = raw["catatan"]
        if note is not None and not isinstance(note, str):
            errors.append(f"Item {index} ({raw['code']}): catatan harus teks.")
            continue
        items.append(SheetItem(raw["level"], raw["code"], *fills, note or None))

    counts = dict.fromkeys(KBLI_LEVELS, 0)
    for item in items:
        if item.level in counts:
            counts[item.level] += 1
    for level, minimum in SAMPLE_SIZES.items():
        if counts[level] < minimum:
            errors.append(f"Sampel {level} kurang dari {minimum}.")
    expected = select_sample(codes_by_level, seed)
    if sorted((i.level, i.code) for i in items) != sorted(expected) and not errors:
        errors.append("Item lembar tidak sama dengan sampel benih ini.")
    if errors:
        raise PdfCheckError(errors)
    return ParsedSheet(seed=seed, items=items, item_counts=counts)


def sheet_result(items: list[SheetItem]) -> str:
    ok = all(i.title_ok and i.description_ok and i.scope_notes_ok for i in items)
    return "SESUAI" if ok else "TIDAK_SESUAI"


def _active_version(session: Session) -> ReferenceVersion:
    version = session.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )
    if version is None:
        raise PdfCheckError(["Kamus KBLI 2025 belum dimuat."])
    return version


def _entries(session: Session, version_id: uuid.UUID) -> list[KbliEntry]:
    return list(session.scalars(select(KbliEntry).where(KbliEntry.version_id == version_id)))


def _codes_by_level(entries: list[KbliEntry]) -> dict[str, list[str]]:
    codes: dict[str, list[str]] = {level: [] for level in KBLI_LEVELS}
    for entry in entries:
        codes[entry.level].append(entry.code)
    return codes


def sample_sheet(session: Session, seed: int) -> dict:
    version = _active_version(session)
    entries = _entries(session, version.id)
    return build_sheet(version.id, version.source_sha256, seed, _codes_by_level(entries),
                       {e.code: e.pdf_page for e in entries})


def record_sheet(session: Session, sheet: object, *, checker_username: str) -> KbliPdfCheck:
    """Simpan hasil pencocokan dalam transaksi pemanggil (commit oleh pemanggil)."""
    checker = session.scalar(select(User).where(User.username == checker_username))
    if checker is None or not checker.is_active or checker.role != STAFF_ROLE:
        raise PdfCheckError(["--checker harus akun staf dinas yang aktif."])
    version = _active_version(session)
    entries = _entries(session, version.id)
    parsed = parse_sheet(sheet, version_id=version.id, source_sha256=version.source_sha256,
                         codes_by_level=_codes_by_level(entries))
    by_code = {e.code: e for e in entries}
    result = sheet_result(parsed.items)
    check = KbliPdfCheck(
        id=uuid.uuid4(),
        version_id=version.id,
        sample_seed=parsed.seed,
        checker_id=checker.id,
        result=result,
        item_counts=parsed.item_counts,
    )
    session.add(check)
    session.flush()
    session.add_all(
        KbliPdfCheckItem(
            check_id=check.id, entry_id=by_code[item.code].id, title_ok=item.title_ok,
            description_ok=item.description_ok, scope_notes_ok=item.scope_notes_ok,
            note=item.note,
        )
        for item in parsed.items
    )
    session.flush()
    if result == "SESUAI" and version.pdf_match_status == "BELUM_DICOCOKKAN":
        session.execute(
            update(ReferenceVersion)
            .where(ReferenceVersion.id == version.id)
            .values(pdf_match_status="DICOCOKKAN", pdf_matched_at=func.now(),
                    pdf_matched_by=checker.id)
        )
        session.flush()
    return check


def _inside_reference_local(path: Path) -> bool:
    try:
        path.resolve().relative_to(Path(REFERENCE_LOCAL_DIR).resolve())
    except ValueError:
        return False
    return True


def main(argv: list[str] | None = None) -> None:
    from app.db import new_session

    parser = argparse.ArgumentParser(description="Pencocokan sampel kamus KBLI terhadap PDF.")
    sub = parser.add_subparsers(dest="command", required=True)
    sample = sub.add_parser("sample", help="tulis lembar periksa kosong (30 entri terstrata)")
    sample.add_argument("--seed", required=True, type=int)
    sample.add_argument("--out", required=True, type=Path)
    record = sub.add_parser("record", help="catat lembar yang sudah diisi pemeriksa manusia")
    record.add_argument("--file", required=True, type=Path)
    record.add_argument("--checker", required=True, help="username staf dinas pemeriksa")
    args = parser.parse_args(argv)

    session = new_session()
    try:
        if args.command == "sample":
            if not _inside_reference_local(args.out):
                raise PdfCheckError(["Lembar hanya boleh ditulis ke Apps/data/reference-local/."])
            sheet = sample_sheet(session, args.seed)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(sheet, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
            print(f"Lembar periksa ditulis: {args.out.name} ({len(sheet['items'])} entri).")
            return
        try:
            sheet = json.loads(args.file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PdfCheckError(["Lembar periksa tidak dapat dibaca."]) from exc
        check = record_sheet(session, sheet, checker_username=args.checker)
        session.commit()
        print(f"Pencocokan dicatat: hasil {check.result}, {sum(check.item_counts.values())} entri.")
    except PdfCheckError as exc:
        session.rollback()
        print("Gagal:", file=sys.stderr)
        for error in exc.errors:
            print(f"- {error}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()
