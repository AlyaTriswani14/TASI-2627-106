"""Validasi CSV referensi wilayah Kemendagri (KT-188; `app.services.wilayah_ingest`)."""

import pytest

from app.services import wilayah_ingest as wi

HEADER = "kode_kecamatan,nama_kecamatan,kode_desa,nama_desa,jenis\n"
GOOD = (
    HEADER
    + "12.12.01,Balige,12.12.01.1034,Balige I,Kelurahan\n"
    + "12.12.01,Balige,12.12.01.2003,Hutanamora,Desa\n"
    + "12.12.02,Laguboti,12.12.02.2003,Sintong Marnipi,Desa\n"
)


def _reasons(text: str) -> list[str]:
    _, violations = wi.validate_csv(text.encode("utf-8"))
    return [v.reason for v in violations]


def test_official_file_is_valid_toba_16_kecamatan_244_desa() -> None:
    parsed, violations = wi.validate_csv(wi.OFFICIAL_FILE.read_bytes())
    assert violations == []
    assert parsed.counts() == {"KECAMATAN": 16, "DESA": 231, "KELURAHAN": 13}
    assert all(code.startswith("12.12.") for code in parsed.districts)


def test_good_csv_parsed_with_bom_tolerated() -> None:
    parsed, violations = wi.validate_csv(("﻿" + GOOD).encode("utf-8"))
    assert violations == []
    assert parsed.districts == {"12.12.01": "Balige", "12.12.02": "Laguboti"}
    assert [v.code for v in parsed.villages] == ["12.12.01.1034", "12.12.01.2003",
                                                 "12.12.02.2003"]


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        ("12.12.1,Balige,12.12.01.2099,Desa X,Desa", "KODE_KECAMATAN_TIDAK_SAH"),
        ("12.12.01,Balige,12.12.01.209,Desa X,Desa", "KODE_DESA_TIDAK_SAH"),
        ("12.12.01,Balige,12.12.02.2099,Desa X,Desa", "DESA_BUKAN_ANGGOTA_KECAMATAN"),
        ("12.12.01,Balige,12.12.01.2099,,Desa", "NAMA_KOSONG"),
        ("12.12.01,Balige,12.12.01.2099, Desa X,Desa", "NAMA_TIDAK_RAPI"),
        ("12.12.01,Balige,12.12.01.2099,Desa  X,Desa", "NAMA_TIDAK_RAPI"),
        ("12.12.01,Balige,12.12.01.2099,Desa X,Kelurahan", "JENIS_TIDAK_SESUAI"),
        ("12.12.01,Balige,12.12.01.1099,Desa X,Desa", "JENIS_TIDAK_SESUAI"),
        ("12.12.01,Balige,12.12.01.2003,Hutanamora,Desa", "KODE_DESA_GANDA"),
        ("12.12.01,Balige Baru,12.12.01.2099,Desa X,Desa", "NAMA_KECAMATAN_BERBEDA"),
        ("12.12.01,Balige,12.12.01.2099,Desa X", "JUMLAH_KOLOM_SALAH"),
        ("12.13.01,Lain,12.13.01.2001,Desa X,Desa", "KABUPATEN_BERBEDA"),
    ],
)
def test_each_violation_detected(row: str, reason: str) -> None:
    assert reason in _reasons(GOOD + row + "\n")


def test_all_violations_collected_not_only_first() -> None:
    bad = GOOD + "12.12.01,Balige,12.12.01.209,X,Desa\n12.12.01,Balige,12.12.01.2098,,Desa\n"
    assert _reasons(bad) == ["KODE_DESA_TIDAK_SAH", "NAMA_KOSONG"]


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"\xff\xfe\x00", "BERKAS_BUKAN_UTF8"),
        (b"", "HEADER_TIDAK_SESUAI"),
        (b"kode,nama\n", "HEADER_TIDAK_SESUAI"),
        (HEADER.encode(), "BERKAS_KOSONG"),
    ],
)
def test_file_level_rejections(data: bytes, reason: str) -> None:
    _, violations = wi.validate_csv(data)
    assert [v.reason for v in violations] == [reason]


def test_violation_description_is_indonesian() -> None:
    _, violations = wi.validate_csv((GOOD + "12.12.01,Balige,12.12.01.209,X,Desa\n").encode())
    assert violations[0].describe() == (
        "baris 5 | kode 12.12.01.209 | KODE_DESA_TIDAK_SAH: "
        "Kode desa harus berpola 00.00.00.0000."
    )
