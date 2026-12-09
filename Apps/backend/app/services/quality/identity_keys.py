"""Kunci identitas untuk aturan duplikat impor (research R10; FR-017).

`identity_key()`: NFKC, `casefold`, lalu semua karakter yang bukan huruf/angka Unicode dihapus;
nilai kosong menjadi `None`. Kolom `*_norm` dan aturan duplikat formulir fitur 001 tidak memakai
fungsi ini. Salinan beku ada di migrasi 0005 untuk pengisian data lama.
"""

import re
import unicodedata

_NOT_ALNUM = re.compile(r"[\W_]+")


def identity_key(value: str | None) -> str | None:
    if not value:
        return None
    folded = unicodedata.normalize("NFKC", value).casefold()
    cleaned = _NOT_ALNUM.sub("", folded)
    return cleaned or None
