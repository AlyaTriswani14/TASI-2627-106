"""Sampel pencocokan PDF dan validasi lembar periksa (fitur 003 T036; R4, FR-005, KT-129).

Lembar di sini dibuat oleh kode uji (sintetis), bukan hasil pemeriksaan PDF oleh manusia.
"""

import copy
import uuid

import pytest

from app.services.standardization import kbli_pdf_check as pdf

VERSION_ID = uuid.UUID("00000000-0000-4000-8000-000000000003")
SHA = "a" * 64
FILL_KEYS = ("judul_sesuai", "uraian_sesuai", "cakupan_pengecualian_sesuai")


def _codes() -> dict[str, list[str]]:
    letters = [chr(c) for c in range(ord("A"), ord("V") + 1)]
    return {
        "KATEGORI": letters,
        "GOLONGAN_POKOK": [f"{n:02d}" for n in range(1, 41)],
        "GOLONGAN": [f"{n:03d}" for n in range(10, 90)],
        "SUBGOLONGAN": [f"{n:04d}" for n in range(100, 200)],
        "KELOMPOK": [f"{n:05d}" for n in range(1000, 1300)],
    }


def _pages() -> dict[str, str]:
    return {code: str(100 + i) for i, code in
            enumerate(c for codes in _codes().values() for c in codes)}


def _sheet(seed: int = 20261209) -> dict:
    return pdf.build_sheet(VERSION_ID, SHA, seed, _codes(), _pages())


def _filled(seed: int = 20261209, value: bool = True) -> dict:
    sheet = _sheet(seed)
    for item in sheet["items"]:
        for key in FILL_KEYS:
            item[key] = value
    return sheet


def _parse(sheet: dict):
    return pdf.parse_sheet(sheet, version_id=VERSION_ID, source_sha256=SHA, codes_by_level=_codes())


def test_sample_sizes_5_5_5_5_10() -> None:
    sample = pdf.select_sample(_codes(), 7)
    counts: dict[str, int] = {}
    for level, _ in sample:
        counts[level] = counts.get(level, 0) + 1
    assert counts == {"KATEGORI": 5, "GOLONGAN_POKOK": 5, "GOLONGAN": 5, "SUBGOLONGAN": 5,
                      "KELOMPOK": 10}
    assert len(set(sample)) == 30


def test_sample_deterministic_for_same_seed() -> None:
    assert pdf.select_sample(_codes(), 7) == pdf.select_sample(_codes(), 7)
    # Urutan masukan tidak memengaruhi sampel (kode diurutkan lebih dulu).
    shuffled = {k: list(reversed(v)) for k, v in _codes().items()}
    assert pdf.select_sample(shuffled, 7) == pdf.select_sample(_codes(), 7)
    assert pdf.select_sample(_codes(), 7) != pdf.select_sample(_codes(), 8)


def test_sheet_contains_only_code_level_pdf_page_and_empty_fields() -> None:
    sheet = _sheet()
    assert sheet["version_id"] == str(VERSION_ID)
    assert sheet["source_sha256"] == SHA
    assert sheet["sample_seed"] == 20261209
    assert len(sheet["items"]) == 30
    for item in sheet["items"]:
        assert set(item) == {"level", "code", "pdf_page", *FILL_KEYS, "catatan"}
        assert all(item[key] is None for key in FILL_KEYS)
        assert item["catatan"] is None
        assert item["pdf_page"] == _pages()[item["code"]]


def test_filled_sheet_all_true_is_sesuai() -> None:
    parsed = _parse(_filled())
    assert len(parsed.items) == 30
    assert pdf.sheet_result(parsed.items) == "SESUAI"
    assert parsed.item_counts == {"KATEGORI": 5, "GOLONGAN_POKOK": 5, "GOLONGAN": 5,
                                  "SUBGOLONGAN": 5, "KELOMPOK": 10}


@pytest.mark.parametrize("key", FILL_KEYS)
def test_one_false_gives_tidak_sesuai(key: str) -> None:
    sheet = _filled()
    sheet["items"][3][key] = False
    assert pdf.sheet_result(_parse(sheet).items) == "TIDAK_SESUAI"


def test_record_rejects_sheet_from_other_version() -> None:
    sheet = _filled()
    sheet["version_id"] = str(uuid.uuid4())
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)
    sheet = _filled()
    sheet["source_sha256"] = "b" * 64
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)


def test_record_rejects_incomplete_sample() -> None:
    sheet = _filled()
    removed = next(i for i in sheet["items"] if i["level"] == "KELOMPOK")
    sheet["items"].remove(removed)
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)


def test_record_rejects_swapped_code() -> None:
    sheet = _filled()
    sampled = {i["code"] for i in sheet["items"]}
    other = next(c for c in _codes()["KELOMPOK"] if c not in sampled)
    next(i for i in sheet["items"] if i["level"] == "KELOMPOK")["code"] = other
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)


@pytest.mark.parametrize("bad", [None, "ya", 1])
def test_record_rejects_empty_or_non_boolean_fill(bad: object) -> None:
    sheet = _filled()
    sheet["items"][0]["uraian_sesuai"] = bad
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)


def test_record_rejects_unknown_format_or_keys() -> None:
    sheet = _filled()
    sheet["format"] = "lain"
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)
    sheet = copy.deepcopy(_filled())
    sheet["items"][0]["judul"] = "teks tambahan"
    with pytest.raises(pdf.PdfCheckError):
        _parse(sheet)
