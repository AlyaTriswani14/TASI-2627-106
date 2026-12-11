"""Validasi ingest kamus KBLI dengan kamus mini (fitur 003 T034; R3, FR-003, KT-128, KT-147).

Tanpa basis data: `validate_workbook` membaca bita workbook dan mengembalikan entri beserta seluruh
pelanggaran `(sheet, baris, kode, alasan)`. Jumlah harapan kamus mini berasal dari kode uji.
"""

import pytest

from app.services.standardization import kbli_ingest
from tests.fixtures import xlsx_builder as builder


def _validate(data: bytes):
    return kbli_ingest.validate_workbook(data, expected_counts=builder.KBLI_MINI_COUNTS)


def test_mini_dictionary_is_valid() -> None:
    entries, violations = _validate(builder.build_kbli_mini())
    assert violations == []
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry.level] = counts.get(entry.level, 0) + 1
    assert counts == builder.KBLI_MINI_COUNTS


def test_mini_dictionary_entries_hierarchy_and_pages() -> None:
    entries, _ = _validate(builder.build_kbli_mini())
    by_code = {e.code: e for e in entries}
    assert by_code["A"].parent_code is None and by_code["A"].category_code == "A"
    assert by_code["01"].parent_code == "A"
    assert by_code["10794"].parent_code == "1079"
    assert by_code["10794"].category_code == "C"
    assert by_code["01111"].source_sheet == "Kamus 5 Digit"
    assert by_code["01111"].source_row == builder.KBLI_HEADER_ROW + 1
    for entry in entries:
        assert entry.book_page.isdigit() and entry.pdf_page.isdigit()
        assert isinstance(entry.code, str)


@pytest.mark.parametrize("name", sorted(builder.build_kbli_broken()))
def test_each_broken_variant_reports_violation(name: str) -> None:
    data, reason, sheet = builder.build_kbli_broken()[name]
    _, violations = _validate(data)
    assert violations, name
    matching = [v for v in violations if v.reason == reason and v.sheet == sheet]
    assert matching, (name, violations)
    for violation in violations:
        # Setiap pelanggaran menyebut sheet dan alasan; baris/kode bila berlaku.
        assert violation.sheet and violation.reason in kbli_ingest.REASONS


def test_row_violation_names_row_and_code() -> None:
    data, _, _ = builder.build_kbli_broken()["judul_kosong"]
    _, violations = _validate(data)
    (violation,) = [v for v in violations if v.reason == "JUDUL_KOSONG"]
    assert violation.sheet == "Golongan Pokok"
    assert violation.row == builder.KBLI_HEADER_ROW + 2
    assert violation.code == "10"


def test_prefix_mismatch_10794_under_1071() -> None:
    data, _, _ = builder.build_kbli_broken()["awalan_induk"]
    _, violations = _validate(data)
    assert any(
        v.reason == "KODE_TIDAK_DIAWALI_INDUK" and v.code == "10794" for v in violations
    )


def test_all_violations_collected_not_first_only() -> None:
    sheets = builder.kbli_mini_rows()
    builder._kbli_row(sheets, "Golongan Pokok", "10")[1] = ""
    builder._kbli_row(sheets, "Kategori", "A")[2] = "12a"
    builder._kbli_row(sheets, "Kamus 5 Digit", "01111")[0] = 1111
    _, violations = _validate(builder.build_kbli_workbook(sheets))
    reasons = {v.reason for v in violations}
    assert {"JUDUL_KOSONG", "HALAMAN_TIDAK_SAH", "KODE_BUKAN_TEKS"} <= reasons


def test_leading_zero_never_repaired() -> None:
    data, _, _ = builder.build_kbli_broken()["kode_numerik"]
    entries, violations = _validate(data)
    (violation,) = [v for v in violations if v.reason == "KODE_BUKAN_TEKS"]
    assert violation.code == "1111"
    assert "01111" not in {e.code for e in entries}


@pytest.mark.parametrize("value", ["12a", 12.5, True, -3, None, ""])
def test_invalid_page_values(value: object) -> None:
    sheets = builder.kbli_mini_rows()
    builder._kbli_row(sheets, "Kategori", "A")[2] = value
    _, violations = _validate(builder.build_kbli_workbook(sheets))
    assert [(v.sheet, v.code, v.reason) for v in violations] == [
        ("Kategori", "A", "HALAMAN_TIDAK_SAH")
    ]


def test_valid_page_text_digits_and_zero_int_kt147() -> None:
    entries, violations = _validate(builder.build_kbli_valid_variants())
    assert violations == []
    by_code = {e.code: e for e in entries}
    assert by_code["A"].book_page == "0231"
    assert by_code["C"].pdf_page == "0"


def test_title_trimmed_description_kept_as_is() -> None:
    entries, _ = _validate(builder.build_kbli_valid_variants())
    by_code = {e.code: e for e in entries}
    assert by_code["01"].title == "GOLONGAN POKOK UJI 01"
    assert by_code["01111"].description == "Baris pertama uraian.\n- butir kedua  "


def test_default_expected_counts_are_official() -> None:
    assert kbli_ingest.EXPECTED_COUNTS == {
        "KATEGORI": 22, "GOLONGAN_POKOK": 87, "GOLONGAN": 257, "SUBGOLONGAN": 519,
        "KELOMPOK": 1559,
    }
    # Kamus mini ditolak dengan jumlah resmi.
    _, violations = kbli_ingest.validate_workbook(builder.build_kbli_mini())
    assert {v.reason for v in violations} == {"JUMLAH_SALAH"}


def test_expected_counts_not_settable_from_cli() -> None:
    with pytest.raises(SystemExit) as excinfo:
        kbli_ingest.main(["--file", "x.xlsx", "--expected-counts", "1,1,1,1,1"])
    assert excinfo.value.code == 2
