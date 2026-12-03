"""Uji unit normalisasi nama untuk deteksi duplikat (T072; research R15, KT-17)."""

import pytest

from app.services.duplicates import normalize_name


def test_normalize_name_ignores_case_and_all_whitespace() -> None:
    assert normalize_name("Tenun  Ulos") == "tenunulos"
    assert normalize_name("TenunUlos") == "tenunulos"
    assert normalize_name("tenunulos") == "tenunulos"
    assert normalize_name("  Tenun\t\nUlos  ") == "tenunulos"


@pytest.mark.parametrize("empty", [None, "", "   ", "\t\n"])
def test_normalize_name_empty_never_matches(empty: str | None) -> None:
    assert normalize_name(empty) is None
