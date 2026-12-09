"""Evaluasi baris pratinjau (research R5, R6; FR-006–FR-008; data-model 002 §11; T031).

Status dan kode temuan setiap baris fixture campuran dibandingkan dengan kuncinya. Uji evaluasi
per baris mengabaikan kode `DUPLIKAT_*` (dibandingkan dengan `status_tanpa_duplikat`); uji kandidat
duplikat (T065) membandingkan kunci penuh.
"""

import pytest
from app.services.imports.duplicates import (
    ExistingBusiness,
    RowKeys,
    find_matches,
    row_keys,
    with_duplicates,
)

from app.services.imports.preview import RegionIndex, evaluate_row, reconcile_corrections
from app.services.imports.xlsx_reader import data_rows, read_workbook
from app.services.quality.identity_keys import identity_key
from app.settings import DEFAULT_REQUIRED_SUBMIT_FIELDS
from tests.fixtures import xlsx_builder as builder

D1, D2 = "99.99.01", "99.99.02"
A, A2, B = "99.99.01.2001", "99.99.01.2002", "99.99.02.2001"
REGIONS = RegionIndex(
    districts={D1: builder.KEC_1, D2: builder.KEC_2},
    villages=[(A, D1, builder.DESA_A), (A2, D1, builder.DESA_A2), (B, D2, builder.DESA_B)],
)
REQUIRED = tuple(DEFAULT_REQUIRED_SUBMIT_FIELDS)
MAPPING = builder.MIXED_MAPPING


@pytest.fixture(scope="module")
def mixed() -> tuple[dict[int, dict], dict]:
    data, key = builder.build_mixed()
    rows, _ = data_rows(read_workbook(data).sheet("Data"), key["header_row"])
    return dict(rows), key


def _eval(cells: dict, mapping: dict = MAPPING, regions: RegionIndex = REGIONS, **kwargs):
    return evaluate_row(cells, mapping, regions, required_fields=REQUIRED, **kwargs)


def _codes(result) -> list[list[str]]:
    return sorted([f["field"], f["code"]] for f in result.findings)


def test_every_fixture_row_matches_key(mixed) -> None:
    rows, key = mixed
    assert sorted(rows) == sorted(int(n) for n in key["rows"])
    for number, expected in key["rows"].items():
        result = _eval(rows[int(number)])
        expected_codes = [c for c in expected["codes"] if not c[1].startswith("DUPLIKAT_")]
        assert _codes(result) == expected_codes, number
        assert result.status == expected["status_tanpa_duplikat"], number


def test_valid_row_values(mixed) -> None:
    rows, _ = mixed
    result = _eval(rows[4])
    assert result.village_code == A and result.district_code == D1
    assert result.source_no == "1"
    assert result.mapped_values == {
        "owner_name": "Pengusaha Contoh 101",
        "nik": "0999010101900101",
        "address": "Jalan Contoh 101",
        "village_code": A,
        "district_code": D1,
        "business_type_raw": "tenun ulos",
        "nib": "0999000000101",
        "has_nib": True,
        "capital_idr": 2_500_000,
        "capital_origin": "IMPOR_ANGKA_SUMBER",
        "capital_source_text": "2500000",
        "phone": "080011110101",
    }


def test_region_case_and_spaces_ignored_prefix_kept(mixed) -> None:
    rows, _ = mixed
    assert _eval(rows[5]).village_code == A  # "desa contoh a" / "KECAMATAN CONTOH SATU"
    assert _eval(rows[20]).village_code == B  # spasi berlebih
    cells = dict(rows[4])
    cells["E"] = {"t": "s", "v": "Contoh A"}  # tanpa awalan "Desa": tidak ditebak
    assert ["village", "WILAYAH_TIDAK_DITEMUKAN"] in _codes(_eval(cells))


def test_same_village_name_in_two_districts() -> None:
    regions = RegionIndex(
        districts={D1: "Kecamatan Satu", D2: "Kecamatan Dua"},
        villages=[("99.99.01.3001", D1, "Desa Sama"), ("99.99.02.3001", D2, "Desa Sama")],
    )
    mapping = {"village": "A", "district": "B"}
    one = _eval({"A": {"t": "s", "v": "Desa Sama"}, "B": {"t": "s", "v": "Kecamatan Dua"}},
                mapping, regions)
    assert one.village_code == "99.99.02.3001" and one.district_code == D2


def test_numeric_identity_cells_not_transferred(mixed) -> None:
    rows, _ = mixed
    nik_number = _eval(rows[5])
    assert ["nik", "FORMAT_TIDAK_VALID_ANGKA_EXCEL"] in _codes(nik_number)
    assert nik_number.mapped_values["nik"] is None
    nik_scientific = _eval(rows[6])
    assert ["nik", "FORMAT_TIDAK_VALID_ANGKA_EXCEL"] in _codes(nik_scientific)
    phone_number = _eval(rows[19])
    assert ["phone", "FORMAT_TIDAK_VALID_ANGKA_EXCEL"] in _codes(phone_number)
    assert phone_number.mapped_values["phone"] is None
    cells = dict(rows[4])
    cells["H"] = {"t": "n", "v": "999000000101"}
    nib_number = _eval(cells)
    assert ["nib", "FORMAT_TIDAK_VALID_ANGKA_EXCEL"] in _codes(nib_number)
    assert nib_number.mapped_values["nib"] is None
    assert nib_number.mapped_values["has_nib"] is None


def test_nik_not_16_digits(mixed) -> None:
    rows, _ = mixed
    result = _eval(rows[20])
    assert ["nik", "FORMAT_TIDAK_VALID"] in _codes(result)
    assert result.mapped_values["nik"] is None


def test_text_too_long_not_truncated(mixed) -> None:
    rows, _ = mixed
    result = _eval(rows[19])
    assert ["owner_name", "TEKS_TERLALU_PANJANG"] in _codes(result)
    assert result.mapped_values["owner_name"] is None
    cells = dict(rows[4])
    cells["G"] = {"t": "s", "v": "j" * 201}
    cells["D"] = {"t": "s", "v": "a" * 501}
    codes = _codes(_eval(cells))
    assert ["business_type", "TEKS_TERLALU_PANJANG"] in codes
    assert ["address", "TEKS_TERLALU_PANJANG"] in codes


def test_name_and_type_both_empty_is_problem(mixed) -> None:
    rows, _ = mixed
    result = _eval(rows[11])
    assert result.status == "BERMASALAH"
    assert _codes(result) == [["owner_name", "NAMA_DAN_JENIS_KOSONG"]]


def test_unmapped_required_attribute(mixed) -> None:
    rows, _ = mixed
    mapping = {k: v for k, v in MAPPING.items() if k not in ("nik", "capital", "phone")}
    codes = _codes(_eval(rows[4], mapping))
    assert ["nik", "ATRIBUT_TIDAK_ADA_DI_SUMBER"] in codes
    assert ["capital", "ATRIBUT_TIDAK_ADA_DI_SUMBER"] in codes
    # Telepon bukan atribut wajib aktif: tidak dipetakan tanpa temuan.
    assert not any(field == "phone" for field, _ in codes)


def _correction(field: str, action: str, value=None, *, stale: bool = False) -> dict:
    return {"field": field, "action": action, "value": value, "by": "staf-uji",
            "at": "2026-12-05T00:00:00+00:00", "stale": stale}


def test_village_correction_resolves_region_problem(mixed) -> None:
    rows, _ = mixed
    result = _eval(rows[6], corrections=[_correction("village", "PILIH_DESA", B)])
    assert result.village_code == B and result.district_code == D2
    codes = _codes(result)
    assert ["village", "WILAYAH_DIKOREKSI"] in codes
    assert ["village", "WILAYAH_TIDAK_COCOK"] not in codes
    assert result.status == "VALID_DENGAN_TEMUAN"


def test_capital_corrections(mixed) -> None:
    rows, _ = mixed
    fixed = _eval(
        rows[7],
        corrections=[_correction("village", "PILIH_DESA", A),
                     _correction("capital", "ISI_MODAL", 3_000_000)],
    )
    assert fixed.mapped_values["capital_idr"] == 3_000_000
    assert fixed.mapped_values["capital_origin"] == "IMPOR_KOREKSI_STAF"
    assert ["capital", "MODAL_DIKOREKSI"] in _codes(fixed)
    assert fixed.status == "VALID_DENGAN_TEMUAN"

    emptied = _eval(rows[8], corrections=[_correction("capital", "MODAL_KOSONG")])
    assert emptied.mapped_values["capital_idr"] is None
    assert emptied.mapped_values["capital_origin"] == "IMPOR_DIKOSONGKAN_STAF"
    assert _codes(emptied) == [["capital", "MODAL_DIKOSONGKAN_STAF"]]
    assert emptied.status == "VALID_DENGAN_TEMUAN"


def test_latest_correction_for_a_field_wins(mixed) -> None:
    rows, _ = mixed
    result = _eval(rows[8], corrections=[_correction("capital", "MODAL_KOSONG"),
                                         _correction("capital", "ISI_MODAL", 5)])
    assert result.mapped_values["capital_idr"] == 5


def test_excluded_overrides_everything(mixed) -> None:
    rows, _ = mixed
    assert _eval(rows[7], excluded=True).status == "DIKECUALIKAN"


def test_unmapped_attribute_marks_corrections_stale(mixed) -> None:
    rows, _ = mixed
    corrections = [_correction("village", "PILIH_DESA", A),
                   _correction("capital", "ISI_MODAL", 3_000_000)]
    mapping = {k: v for k, v in MAPPING.items() if k != "capital"}
    updated, stale_count, cancelled = reconcile_corrections(corrections, MAPPING, mapping)
    assert (stale_count, cancelled) == (1, 0)
    assert [c["stale"] for c in updated] == [False, True]
    assert [c["cancelled"] for c in updated] == [False, False]
    result = _eval(rows[7], mapping, corrections=updated)
    assert result.mapped_values.get("capital_idr") is None
    assert ["capital", "MODAL_DIKOREKSI"] not in _codes(result)
    # Kembali dipetakan ke kolom yang sama: koreksi berlaku lagi.
    again, stale_again, cancelled_again = reconcile_corrections(updated, mapping, MAPPING)
    assert (stale_again, cancelled_again) == (0, 0)
    assert _eval(rows[7], corrections=again).mapped_values["capital_idr"] == 3_000_000


def test_moved_mapping_cancels_corrections(mixed) -> None:
    """KT-87 (revisi): atribut dipetakan ke kolom sumber lain → koreksinya dibatalkan."""
    rows, _ = mixed
    corrections = [_correction("village", "PILIH_DESA", A),
                   _correction("capital", "ISI_MODAL", 3_000_000)]
    moved = {**MAPPING, "capital": "L"}
    updated, stale_count, cancelled = reconcile_corrections(corrections, MAPPING, moved)
    assert (stale_count, cancelled) == (0, 1)
    assert [c["cancelled"] for c in updated] == [False, True]
    assert updated[1]["cancelled_reason"] == "PEMETAAN_DIPINDAH"
    assert updated[1]["stale"] is False
    # Nilai koreksi tetap tersimpan sebagai jejak.
    assert updated[1]["value"] == 3_000_000
    result = _eval(rows[7], moved, corrections=updated)
    assert ["capital", "MODAL_DIKOREKSI"] not in _codes(result)
    assert result.mapped_values["capital_origin"] != "IMPOR_KOREKSI_STAF"
    # Dikembalikan ke kolom semula: pembatalan permanen.
    back, _, cancelled_back = reconcile_corrections(updated, moved, MAPPING)
    assert cancelled_back == 0
    assert back[1]["cancelled"] is True
    assert ["capital", "MODAL_DIKOREKSI"] not in _codes(_eval(rows[7], corrections=back))


def test_moved_after_unmapped_cancels() -> None:
    """Dilepas lalu dipetakan ke kolom lain tetap dibatalkan (kolom dicatat pada koreksi)."""
    entry = {**_correction("capital", "ISI_MODAL", 3_000_000), "columns": {"capital": "I"}}
    unmapped = {k: v for k, v in MAPPING.items() if k != "capital"}
    step1, stale1, cancelled1 = reconcile_corrections([entry], MAPPING, unmapped)
    assert (stale1, cancelled1) == (1, 0)
    step2, stale2, cancelled2 = reconcile_corrections(step1, unmapped, {**MAPPING, "capital": "L"})
    assert (stale2, cancelled2) == (0, 1)
    assert step2[0]["cancelled"] is True


def test_moved_region_column_cancels_village_correction() -> None:
    """Koreksi desa bergantung pada kolom desa dan kecamatan sumber."""
    corrections = [_correction("village", "PILIH_DESA", A),
                   _correction("capital", "ISI_MODAL", 3_000_000)]
    for attribute in ("village", "district"):
        moved = {**MAPPING, attribute: "L"}
        updated, _, cancelled = reconcile_corrections(corrections, MAPPING, moved)
        assert cancelled == 1, attribute
        assert [c["cancelled"] for c in updated] == [True, False], attribute


def test_unchanged_mapping_cancels_nothing() -> None:
    corrections = [_correction("village", "PILIH_DESA", A),
                   _correction("capital", "ISI_MODAL", 3_000_000)]
    updated, stale_count, cancelled = reconcile_corrections(corrections, MAPPING, dict(MAPPING))
    assert (stale_count, cancelled) == (0, 0)
    assert not any(c["cancelled"] for c in updated)


# --- Kandidat duplikat (T065; R10, FR-017; data-model §4) ---------------------------------------

SEED_TWIN = ExistingBusiness(
    id="usaha-02", village_code=A, nik="0999010101900002",
    owner_key=identity_key("Pengusaha Contoh 02"), type_key=identity_key("kopi bubuk"),
)


def _full(rows: dict, *, existing=(SEED_TWIN,), excluded=(), decisions=None):
    decisions = decisions or {}
    base = {n: _eval(cells, excluded=n in excluded) for n, cells in rows.items()}
    keys = [row_keys(n, result, excluded=n in excluded) for n, result in base.items()]
    matches = find_matches(keys, list(existing))
    results = {
        n: with_duplicates(result, matches.get(n, []), decisions.get(n), excluded=n in excluded)
        for n, result in base.items()
    }
    return results, matches


def test_every_fixture_row_matches_full_key(mixed) -> None:
    """SC-001 penuh: kode `DUPLIKAT_*` ikut dibandingkan (kandidat data awal = seed usaha:02)."""
    rows, key = mixed
    results, _ = _full(rows)
    for number, expected in key["rows"].items():
        result = results[int(number)]
        assert _codes(result) == expected["codes"], number
        assert result.status == expected["status"], number


def test_pairs_in_file_name_partner_row(mixed) -> None:
    rows, _ = mixed
    _, matches = _full(rows)
    assert matches[14] == [{"kind": "BARIS", "ref": 4, "reasons": ["NIK_SAMA"]}]
    assert matches[15] == [{"kind": "BARIS", "ref": 4, "reasons": ["NAMA_JENIS_SAMA"]}]
    # Hanya baris yang lebih bawah dari pasangan yang ditandai.
    assert 4 not in matches


def test_candidate_against_existing_business(mixed) -> None:
    rows, _ = mixed
    _, matches = _full(rows)
    assert matches[16] == [{"kind": "USAHA", "ref": "usaha-02",
                            "reasons": ["NIK_SAMA", "NAMA_JENIS_SAMA"]}]
    _, without_seed = _full(rows, existing=())
    assert 16 not in without_seed


def test_one_person_two_businesses_only_nik(mixed) -> None:
    rows, _ = mixed
    _, matches = _full(rows)
    assert matches[18] == [{"kind": "BARIS", "ref": 17, "reasons": ["NIK_SAMA"]}]


def test_excluded_rows_do_not_take_part(mixed) -> None:
    rows, _ = mixed
    results, matches = _full(rows, excluded=(4,))
    assert 14 not in matches and 15 not in matches and 4 not in matches
    assert results[14].status == "VALID_DENGAN_TEMUAN"
    excluded_dup, matches_dup = _full(rows, excluded=(14,))
    assert 14 not in matches_dup
    assert excluded_dup[14].status == "DIKECUALIKAN"


def test_empty_keys_and_other_village_never_match() -> None:
    empty = [RowKeys(1, A, None, None, None, False), RowKeys(2, A, None, None, None, False)]
    assert find_matches(empty, []) == {}
    half = [RowKeys(1, A, None, "pengusaha", None, False),
            RowKeys(2, A, None, "pengusaha", None, False)]
    assert find_matches(half, []) == {}
    other_village = [RowKeys(1, A, "0999010101900101", "x", "y", False),
                     RowKeys(2, A2, "0999010101900101", "x", "y", False)]
    assert find_matches(other_village, []) == {}
    no_village = [RowKeys(1, None, "0999010101900101", "x", "y", False),
                  RowKeys(2, None, "0999010101900101", "x", "y", False)]
    assert find_matches(no_village, []) == {}
    twin_elsewhere = ExistingBusiness(id="lain", village_code=B, nik="0999010101900101",
                                      owner_key="x", type_key="y")
    assert find_matches([RowKeys(1, A, "0999010101900101", "x", "y", False)],
                        [twin_elsewhere]) == {}


def test_duplicate_decision_changes_finding(mixed) -> None:
    rows, _ = mixed
    results, _ = _full(rows, decisions={14: "IMPOR_TERPISAH"})
    assert ["duplicate", "DUPLIKAT_DIIMPOR_TERPISAH"] in _codes(results[14])
    assert ["duplicate", "DUPLIKAT_BELUM_DIPUTUSKAN"] not in _codes(results[14])
    assert results[14].status == "VALID_DENGAN_TEMUAN"
