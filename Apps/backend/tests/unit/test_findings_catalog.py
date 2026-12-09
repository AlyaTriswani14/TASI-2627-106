"""Katalog kode temuan dan penentu status baris (research R6, data-model §4; T007)."""

import re

import pytest

from app.services.quality.findings import (
    FINDINGS,
    MASALAH,
    TEMUAN,
    finding_message,
    row_status,
)

R6_PROBLEMS = {
    "WILAYAH_TIDAK_DITEMUKAN",
    "WILAYAH_TIDAK_COCOK",
    "MODAL_AMBIGU",
    "MODAL_NEGATIF",
    "MODAL_BUKAN_ANGKA",
    "RUMUS_TANPA_NILAI",
    "NAMA_DAN_JENIS_KOSONG",
    "DUPLIKAT_BELUM_DIPUTUSKAN",
}
R6_FINDINGS = {
    "ATRIBUT_KOSONG",
    "ATRIBUT_TIDAK_ADA_DI_SUMBER",
    "FORMAT_TIDAK_VALID",
    "FORMAT_TIDAK_VALID_ANGKA_EXCEL",
    "TEKS_TERLALU_PANJANG",
    "MODAL_DINORMALISASI",
    "MODAL_DIKOSONGKAN_STAF",
    "WILAYAH_DIKOREKSI",
    "MODAL_DIKOREKSI",
    "DUPLIKAT_DIIMPOR_TERPISAH",
}


def test_catalog_is_exactly_r6() -> None:
    assert set(FINDINGS) == R6_PROBLEMS | R6_FINDINGS


@pytest.mark.parametrize("code", sorted(R6_PROBLEMS))
def test_problem_codes_have_masalah_severity(code: str) -> None:
    assert FINDINGS[code].severity == MASALAH


@pytest.mark.parametrize("code", sorted(R6_FINDINGS))
def test_finding_codes_have_temuan_severity(code: str) -> None:
    assert FINDINGS[code].severity == TEMUAN


@pytest.mark.parametrize("code", sorted(R6_PROBLEMS | R6_FINDINGS))
def test_message_is_indonesian_sentence_without_placeholder(code: str) -> None:
    message = finding_message(code)
    assert message and message[0].isupper() and message.endswith(".")
    assert not re.search(r"[{}%]|<[a-z]", message)


def test_unknown_code_rejected() -> None:
    with pytest.raises(KeyError):
        finding_message("KODE_TIDAK_ADA")


def _f(code: str, field: str = "capital") -> dict:
    return {"field": field, "code": code, "severity": FINDINGS[code].severity}


def test_row_status_rules() -> None:
    assert row_status([], excluded=False) == "VALID"
    assert row_status([_f("MODAL_DINORMALISASI")], excluded=False) == "VALID_DENGAN_TEMUAN"
    assert (
        row_status([_f("MODAL_DINORMALISASI"), _f("MODAL_AMBIGU")], excluded=False)
        == "BERMASALAH"
    )
    # Dikecualikan mengesampingkan semua temuan.
    assert row_status([_f("MODAL_AMBIGU")], excluded=True) == "DIKECUALIKAN"
    assert row_status([_f("DUPLIKAT_BELUM_DIPUTUSKAN", "duplicate")], excluded=False) == (
        "BERMASALAH"
    )
