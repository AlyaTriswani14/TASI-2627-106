"""Pembangun fixture .xlsx sintetis yang deterministik (FR-032, research R22; T026).

Semua berkas dibuat dari nol: wilayah contoh fitur 001 (`seed_001.json`), nama "Pengusaha Contoh …",
NIK berawalan `0999`, telepon berawalan `0800`. Tidak ada yang diturunkan dari workbook dinas.

- `build_mixed()` → (bytes, kunci): berkas campuran beserta kunci status/kode per baris.
- `build_hundred()` → bytes: 100 baris data, tiga baris bermasalah (SC-002).
- `build_rows(n)` → bytes: n baris data valid (5.000 untuk SC-003; tidak disimpan).
- `build_rejects()` → {nama: (bytes, reason)}: berkas yang harus ditolak (tidak disimpan).

CLI: `uv run python -m tests.fixtures.xlsx_builder --out ..\\data\\synthetic` menulis
`impor_002_campuran.xlsx`, `impor_002_campuran.kunci.json`, dan `impor_002_seratus.xlsx`.

Kunci (`kunci.json`) berisi untuk setiap nomor baris Excel: `status` dan `codes` lengkap (termasuk
kode duplikat US3), serta `status_tanpa_duplikat` untuk pemeriksaan US1 sebelum deteksi duplikat
dibangun. Kode ditulis sebagai pasangan `[atribut, kode]`.

Keterbatasan: openpyxl tidak dapat menulis .xlsx terenkripsi; berkas bertanda tangan OLE dipakai
sebagai penggantinya. openpyxl juga tidak menulis nilai tersimpan rumus, jadi nilai itu
disisipkan ke XML sheet setelah berkas disimpan.
"""

import argparse
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook

FIXED_TIME = datetime(2026, 12, 1, 8, 0, 0)
MIXED_FILE = "impor_002_campuran.xlsx"
MIXED_KEY_FILE = "impor_002_campuran.kunci.json"
HUNDRED_FILE = "impor_002_seratus.xlsx"
SYNTHETIC_FILES = (MIXED_FILE, MIXED_KEY_FILE, HUNDRED_FILE)

# Wilayah contoh fitur 001 (Apps/data/synthetic/seed_001.json).
KEC_1 = "Kecamatan Contoh Satu"
KEC_2 = "Kecamatan Contoh Dua"
DESA_A = "Desa Contoh A"
DESA_A2 = "Desa Contoh A2"
DESA_B = "Desa Contoh B"
REGION_NAMES = frozenset({KEC_1, KEC_2, DESA_A, DESA_A2, DESA_B})

# Header berejaan lain; kolom L sengaja tanpa nama.
MIXED_HEADERS = [
    "No", "NAMA PENGUSAHA", "NIK", "Alamat", "Desa", "Kec.", "Jenis Usaha", "NIB",
    "Modal Usaha (Rp)", "No Telp", "Keterangan", None,
]
MIXED_COLUMNS = "ABCDEFGHIJKL"
MIXED_MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}
MIXED_HEADER_ROW = 3
HUNDRED_HEADERS = [
    "No", "Nama Pengusaha", "NIK", "Alamat", "Desa", "Kecamatan", "Jenis Usaha", "NIB",
    "Jumlah Modal Usaha", "No. Telpon", "Keterangan",
]
OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


@dataclass(frozen=True)
class Formula:
    expression: str
    cached: int | None = None


@dataclass
class RowSpec:
    cells: dict[str, Any]
    status: str
    codes: list[tuple[str, str]] = field(default_factory=list)
    status_without_duplicates: str | None = None
    duplicate: bool = False


def _person(n: int, desa: str = DESA_A, kec: str = KEC_1, **cells: Any) -> dict[str, Any]:
    """Baris lengkap: semua atribut terisi sehingga tidak ada temuan atribut kosong."""
    base: dict[str, Any] = {
        "B": f"Pengusaha Contoh {n}",
        "C": f"09990101019{n:05d}",
        "D": f"Jalan Contoh {n}",
        "E": desa,
        "F": kec,
        "H": f"09990000{n:05d}",
        "J": f"08001111{n:04d}",
        "K": "sintetis",
    }
    base.update(cells)
    return base


def _mixed_specs() -> list[RowSpec | None]:
    """Baris data mulai baris Excel 4; `None` = baris kosong."""
    dup = ("duplicate", "DUPLIKAT_BELUM_DIPUTUSKAN")
    norm = ("capital", "MODAL_DINORMALISASI")
    long_name = "Pengusaha Contoh 119 " + "X" * 140
    return [
        # 4: valid, modal sel angka bulat tanpa temuan.
        RowSpec(_person(101, G="tenun ulos", I=2_500_000), "VALID"),
        # 5: NIK sebagai angka Excel; desa/kecamatan beda huruf besar/kecil; modal teks.
        RowSpec(
            _person(102, desa="desa contoh a", kec="KECAMATAN CONTOH SATU", C=999010101910002,
                    G="kopi sangrai", I="Rp 1.500.000"),
            "VALID_DENGAN_TEMUAN",
            [("nik", "FORMAT_TIDAK_VALID_ANGKA_EXCEL"), norm],
        ),
        # 6: NIK notasi ilmiah (teks); desa B tidak berada di Kecamatan Satu.
        RowSpec(
            _person(103, desa=DESA_B, C="9.99010101910003E+14", G="anyaman pandan", I="2,5 jt"),
            "BERMASALAH",
            [("nik", "FORMAT_TIDAK_VALID_ANGKA_EXCEL"), ("village", "WILAYAH_TIDAK_COCOK"), norm],
        ),
        # 7: desa tidak ada di referensi; modal perkiraan.
        RowSpec(
            _person(104, desa="Desa Contoh Z", G="keripik", I="sekitar 3 juta"),
            "BERMASALAH",
            [("village", "WILAYAH_TIDAK_DITEMUKAN"), ("capital", "MODAL_AMBIGU")],
        ),
        # 8: modal sel angka negatif.
        RowSpec(_person(105, G="kue lapis", I=-1), "BERMASALAH", [("capital", "MODAL_NEGATIF")]),
        # 9: modal bukan angka.
        RowSpec(
            _person(106, desa=DESA_A2, G="kue basah", I="dua juta"),
            "BERMASALAH",
            [("capital", "MODAL_BUKAN_ANGKA")],
        ),
        # 10: baris kosong.
        None,
        # 11: nama pengusaha dan jenis usaha kosong.
        RowSpec(
            _person(107, B=None, G=None, I=1_000_000),
            "BERMASALAH",
            [("owner_name", "NAMA_DAN_JENIS_KOSONG")],
        ),
        # 12: rumus tanpa nilai tersimpan pada kolom modal.
        RowSpec(
            _person(108, G="warung kelontong", I=Formula("I4+I5")),
            "BERMASALAH",
            [("capital", "RUMUS_TANPA_NILAI")],
        ),
        # 13: rumus dengan nilai tersimpan; NIB bukan 13 digit.
        RowSpec(
            _person(109, G="bengkel motor", H="12345", I=Formula("I4*0.3", cached=750_000)),
            "VALID_DENGAN_TEMUAN",
            [("nib", "FORMAT_TIDAK_VALID")],
        ),
        # 14: NIK sama dengan baris 4 (kandidat duplikat dalam berkas).
        RowSpec(
            _person(110, C="0999010101900101", G="kue kering", I="500 rb"),
            "BERMASALAH",
            [norm, dup],
            status_without_duplicates="VALID_DENGAN_TEMUAN",
            duplicate=True,
        ),
        # 15: nama + jenis sama dengan baris 4 (beda huruf/tanda baca); NIK kosong.
        RowSpec(
            _person(111, B="PENGUSAHA CONTOH 101.", C=None, G="Tenun Ulos", I="1,5 miliar"),
            "BERMASALAH",
            [("nik", "ATRIBUT_KOSONG"), norm, dup],
            status_without_duplicates="VALID_DENGAN_TEMUAN",
            duplicate=True,
        ),
        # 16: kandidat duplikat terhadap data awal (usaha:02 seed_001.json, NIK sama).
        RowSpec(
            _person(112, B="Pengusaha Contoh 02", C="0999010101900002", G="kopi bubuk",
                    I=3_000_000),
            "BERMASALAH",
            [dup],
            status_without_duplicates="VALID",
            duplicate=True,
        ),
        # 17–18: satu orang (NIK sama) dengan dua usaha sah berjenis beda.
        RowSpec(
            _person(117, desa=DESA_B, kec=KEC_2, C="0999020101910017", G="ikan asap",
                    I="Rp1.500.000,-"),
            "VALID_DENGAN_TEMUAN",
            [norm],
        ),
        RowSpec(
            _person(118, desa=DESA_B, kec=KEC_2, B="Pengusaha Contoh 117", C="0999020101910017",
                    G="bengkel sepeda", I="1.500.000,00"),
            "BERMASALAH",
            [norm, dup],
            status_without_duplicates="VALID_DENGAN_TEMUAN",
            duplicate=True,
        ),
        # 19: nama terlalu panjang (tidak dipotong); telepon sebagai angka Excel; modal 0.
        RowSpec(
            _person(119, desa=DESA_A2, B=long_name, G="jahit", I=0, J=80011110019),
            "VALID_DENGAN_TEMUAN",
            [("owner_name", "TEKS_TERLALU_PANJANG"), ("phone", "FORMAT_TIDAK_VALID_ANGKA_EXCEL")],
        ),
        # 20: NIK 15 digit; spasi berlebih pada nama desa; modal "2 M".
        RowSpec(
            _person(120, desa="  Desa   Contoh  B ", kec="kecamatan contoh dua",
                    C="099902010191020", G="anyaman bambu", I="2 M"),
            "BERMASALAH",
            [("nik", "FORMAT_TIDAK_VALID"), ("capital", "MODAL_AMBIGU")],
        ),
        # 21: modal "-" tetap kosong.
        RowSpec(
            _person(121, desa=DESA_B, kec=KEC_2, C="0999020101910021", G="kerupuk", I="-"),
            "VALID_DENGAN_TEMUAN",
            [("capital", "ATRIBUT_KOSONG")],
        ),
        # 22: modal rentang; keterangan berupa tanggal; kolom tanpa nama terisi.
        RowSpec(
            _person(122, desa=DESA_B, kec=KEC_2, C="0999020101910022", G="minuman jahe",
                    I="1-2 juta", K=date(2026, 1, 15), L="catatan internal sintetis"),
            "BERMASALAH",
            [("capital", "MODAL_AMBIGU")],
        ),
        # 23: baris subtotal di bawah tabel.
        RowSpec(
            {"B": "JUMLAH", "I": Formula("SUM(I4:I22)", cached=12_345_678)},
            "BERMASALAH",
            [
                ("nik", "ATRIBUT_KOSONG"),
                ("address", "ATRIBUT_KOSONG"),
                ("village", "WILAYAH_TIDAK_DITEMUKAN"),
                ("business_type", "ATRIBUT_KOSONG"),
                ("nib", "ATRIBUT_KOSONG"),
                ("phone", "ATRIBUT_KOSONG"),
            ],
        ),
    ]


def _write_cell(ws: Any, ref: str, value: Any, cached: dict[str, int]) -> None:
    if isinstance(value, Formula):
        ws[ref] = f"={value.expression}"
        if value.cached is not None:
            cached[ref] = value.cached
    elif value is not None:
        ws[ref] = value


def _inject_cached_values(data: bytes, sheet_path: str, cached: dict[str, int]) -> bytes:
    """Sisipkan nilai tersimpan rumus ke XML sheet (openpyxl menulis `<v />` kosong) dan seragamkan
    waktu entri ZIP."""
    source = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == sheet_path:
                xml = content.decode("utf-8")
                for ref, value in cached.items():
                    xml, count = re.subn(
                        rf'(<c r="{ref}"[^>]*><f>[^<]*</f>)<v ?/>', rf"\g<1><v>{value}</v>", xml
                    )
                    assert count == 1, ref
                content = xml.encode("utf-8")
            elif info.filename == "docProps/core.xml":
                # openpyxl menimpa `modified` dengan waktu simpan; seragamkan agar berkas yang
                # ditulis ulang identik per bita (quickstart §2, KT-122).
                content = re.sub(
                    rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)",
                    rb"\g<1>" + FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode() + rb"\g<2>",
                    content,
                )
            info.date_time = FIXED_TIME.timetuple()[:6]
            target.writestr(info, content)
    return out.getvalue()


def _workbook() -> Workbook:
    wb = Workbook()
    wb.properties.creator = "Pembangun fixture sintetis"
    wb.properties.created = FIXED_TIME
    wb.properties.modified = FIXED_TIME
    wb.properties.lastModifiedBy = "Pembangun fixture sintetis"
    return wb


def _save(wb: Workbook, cached: dict[str, int] | None = None) -> bytes:
    buffer = io.BytesIO()
    wb.save(buffer)
    return _inject_cached_values(buffer.getvalue(), "xl/worksheets/sheet1.xml", cached or {})


def build_mixed() -> tuple[bytes, dict]:
    wb = _workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "DATA UMKM CONTOH (SINTETIS)"
    ws["A2"] = "Kabupaten Contoh, data rekaan untuk uji impor"
    for column, header in zip(MIXED_COLUMNS, MIXED_HEADERS, strict=True):
        if header is not None:
            ws[f"{column}{MIXED_HEADER_ROW}"] = header

    cached: dict[str, int] = {}
    rows: dict[str, dict] = {}
    number = 0
    for offset, spec in enumerate(_mixed_specs()):
        excel_row = MIXED_HEADER_ROW + 1 + offset
        if spec is None:
            continue
        cells = dict(spec.cells)
        if spec.cells.get("B") != "JUMLAH":
            number += 1
            cells.setdefault("A", number)
        for column, value in cells.items():
            _write_cell(ws, f"{column}{excel_row}", value, cached)
        rows[str(excel_row)] = {
            "status": spec.status,
            "status_tanpa_duplikat": spec.status_without_duplicates or spec.status,
            "codes": sorted([list(code) for code in spec.codes]),
            "duplicate": spec.duplicate,
        }

    archive = wb.create_sheet("Arsip")
    archive.sheet_state = "hidden"
    archive.append(["No", "NAMA PENGUSAHA", "Desa"])
    archive.append([1, "Pengusaha Contoh 901", DESA_A])
    archive.append([2, "Pengusaha Contoh 902", DESA_B])

    key = {
        "file": MIXED_FILE,
        "sheet": "Data",
        "header_row": MIXED_HEADER_ROW,
        "mapping": MIXED_MAPPING,
        "skipped_blank": 1,
        "sheets": [
            {"name": "Data", "hidden": False},
            {"name": "Arsip", "hidden": True},
        ],
        "rows": rows,
    }
    key["summary"] = _summary(rows, "status")
    key["summary_tanpa_duplikat"] = _summary(rows, "status_tanpa_duplikat")
    return _save(wb, cached), key


def _summary(rows: dict[str, dict], status_key: str) -> dict[str, int]:
    names = {
        "VALID": "valid",
        "VALID_DENGAN_TEMUAN": "valid_with_findings",
        "BERMASALAH": "problem",
        "DIKECUALIKAN": "excluded",
    }
    summary = dict.fromkeys(names.values(), 0)
    for row in rows.values():
        summary[names[row[status_key]]] += 1
    summary["skipped_blank"] = 1
    return summary


def _plain_rows(ws: Any, count: int, *, prefix: str, start_nik: int) -> None:
    ws.append(HUNDRED_HEADERS)
    regions = ((DESA_A, KEC_1), (DESA_A2, KEC_1), (DESA_B, KEC_2))
    for i in range(1, count + 1):
        desa, kec = regions[i % 3]
        ws.append(
            [
                i,
                f"Pengusaha Contoh {prefix}{i:04d}",
                f"0999{start_nik + i:012d}",
                f"Jalan Contoh {i}",
                desa,
                kec,
                f"usaha contoh {prefix}{i:04d}",
                f"0999{start_nik + i:09d}",
                1_000_000 + i * 1_000,
                f"0800{i:08d}",
                "sintetis",
            ]
        )


def build_hundred() -> bytes:
    """100 baris data; baris Excel 11, 51, dan 91 bermasalah (modal ambigu, desa tak dikenal,
    modal negatif)."""
    wb = _workbook()
    ws = wb.active
    ws.title = "Data"
    _plain_rows(ws, 100, prefix="S", start_nik=30_000)
    ws["I11"] = "sekitar 2 juta"
    ws["E51"] = "Desa Contoh Z"
    ws["I91"] = -5
    return _save(wb)


HUNDRED_PROBLEM_ROWS = (11, 51, 91)


def build_rows(count: int) -> bytes:
    wb = _workbook()
    ws = wb.active
    ws.title = "Data"
    _plain_rows(ws, count, prefix="N", start_nik=100_000)
    return _save(wb)


def build_rejects() -> dict[str, tuple[bytes, str]]:
    valid = build_rows(3)
    no_workbook = io.BytesIO()
    with zipfile.ZipFile(no_workbook, "w") as archive:
        archive.writestr("isi.txt", "bukan berkas Excel")
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
        archive.writestr("xl/bom.bin", b"\0" * (20 * 1024 * 1024))
    return {
        "bukan_zip": (b"Ini teks biasa, bukan berkas Excel.\n" * 4, "BUKAN_XLSX"),
        "zip_terpotong": (valid[: len(valid) // 2], "RUSAK"),
        "tanpa_workbook": (no_workbook.getvalue(), "BUKAN_XLSX"),
        "bom_zip": (bomb.getvalue(), "TIDAK_AMAN"),
        "tanda_tangan_ole": (OLE_SIGNATURE + b"\0" * 4096, "TERLINDUNGI_ATAU_XLS"),
    }


def build_empty() -> bytes:
    """Workbook tanpa sheet berisi data."""
    wb = _workbook()
    wb.active.title = "Kosong"
    return _save(wb)


def write_synthetic(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    mixed, key = build_mixed()
    written = [out_dir / MIXED_FILE, out_dir / MIXED_KEY_FILE, out_dir / HUNDRED_FILE]
    written[0].write_bytes(mixed)
    written[1].write_text(
        json.dumps(key, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    written[2].write_bytes(build_hundred())
    return written


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Menulis fixture impor sintetis fitur 002.")
    parser.add_argument("--out", required=True, type=Path, help="folder tujuan")
    args = parser.parse_args(argv)
    for path in write_synthetic(args.out):
        print(f"Ditulis: {path.name}")


if __name__ == "__main__":
    main()
