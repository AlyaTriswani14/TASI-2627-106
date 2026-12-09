"""Kunci identitas untuk aturan duplikat impor (research R10; T005)."""

import pytest

from app.services.quality.identity_keys import identity_key


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Pengusaha Contoh 01", "pengusahacontoh01"),
        ("PENGUSAHA  CONTOH 01.", "pengusahacontoh01"),
        ("pengusaha-contoh, 01", "pengusahacontoh01"),
        ("  Tenun   Ulos ", "tenunulos"),
        ("Kopi\tBubuk\n", "kopibubuk"),
        # NFKC: huruf lebar penuh dan ligatur diseragamkan.
        ("ＰＥＮＧＵＳＡＨＡ", "pengusaha"),
        ("ﬁlm", "film"),
    ],
)
def test_case_punctuation_and_spaces_ignored(value: str, expected: str) -> None:
    assert identity_key(value) == expected


@pytest.mark.parametrize("value", [None, "", "   ", ".,-/", "\t\n", "—"])
def test_empty_or_punctuation_only_is_none(value: str | None) -> None:
    assert identity_key(value) is None


def test_accented_letters_and_digits_kept() -> None:
    assert identity_key("Usaha Kue Bolu Pandan 2") == "usahakuebolupandan2"
    assert identity_key("Café Contoh") == "cafécontoh"
    assert identity_key("Ñandú 07") == "ñandú07"


def test_same_key_for_variants() -> None:
    assert identity_key("Pengusaha Contoh 101") == identity_key("PENGUSAHA CONTOH 101.")
