"""Usulan dan validasi pemetaan kolom (research R4; FR-003–FR-004; T030)."""

import pytest

from app.services.imports.mapping import (
    ATTRIBUTE_KEYS,
    load_synonyms,
    normalize_header,
    suggest_mapping,
    validate_mapping,
)
from tests.fixtures import xlsx_builder as builder


def _columns(headers: list[str | None]) -> list[dict]:
    letters = "ABCDEFGHIJKLMNOP"
    return [
        {"key": letters[i], "header": h, "label": h or f"Kolom tanpa nama ({letters[i]})"}
        for i, h in enumerate(headers)
    ]


def test_eleven_reference_attributes() -> None:
    assert ATTRIBUTE_KEYS == (
        "no", "owner_name", "nik", "address", "village", "district", "business_type", "nib",
        "capital", "phone", "note",
    )
    synonyms = load_synonyms()
    assert synonyms["version"] == "contoh-2026-12"
    assert set(synonyms["synonyms"]) == set(ATTRIBUTE_KEYS)


@pytest.mark.parametrize(
    ("header", "normalized"),
    [("NAMA PENGUSAHA", "namapengusaha"), ("No Telp", "notelp"),
     ("Modal Usaha (Rp)", "modalusaharp"), ("Kec.", "kec"), ("  No. Telpon ", "notelpon")],
)
def test_normalize_header(header: str, normalized: str) -> None:
    assert normalize_header(header) == normalized


def test_mixed_fixture_headers_suggested_to_right_attributes() -> None:
    mapping, duplicates = suggest_mapping(_columns(builder.MIXED_HEADERS))
    assert mapping == builder.MIXED_MAPPING
    assert duplicates == []


def test_spec_examples() -> None:
    mapping, _ = suggest_mapping(
        _columns(["NAMA PENGUSAHA", "No Telp", "Modal Usaha (Rp)", "Kec.", "Lainnya"])
    )
    assert mapping == {"owner_name": "A", "phone": "B", "capital": "C", "district": "D"}


def test_two_columns_for_one_attribute_only_first_suggested() -> None:
    columns = _columns(["Desa", "Kelurahan", "Kecamatan", "Telp", "HP"])
    mapping, duplicates = suggest_mapping(columns)
    assert mapping == {"village": "A", "district": "C", "phone": "D"}
    assert duplicates == ["B", "E"]


def test_no_fuzzy_matching() -> None:
    mapping, _ = suggest_mapping(_columns(["Nama Pengusah", "Kecamatn", None]))
    assert mapping == {}


def _errors(mapping: dict, columns: list[str]) -> dict[str, str]:
    return {e.field: e.message for e in validate_mapping(mapping, columns)}


def test_valid_mapping_has_no_errors() -> None:
    assert _errors(builder.MIXED_MAPPING, list("ABCDEFGHIJKL")) == {}


def test_village_and_district_required() -> None:
    errors = _errors({"owner_name": "A"}, list("ABC"))
    assert set(errors) == {"mapping.village", "mapping.district"}


def test_same_column_for_two_attributes_rejected() -> None:
    errors = _errors({"village": "A", "district": "B", "owner_name": "C", "address": "C"},
                     list("ABC"))
    assert set(errors) == {"mapping.address"}


def test_unknown_attribute_and_unknown_column_rejected() -> None:
    errors = _errors({"village": "A", "district": "B", "omzet": "C", "phone": "Z"}, list("ABC"))
    assert set(errors) == {"mapping.omzet", "mapping.phone"}
