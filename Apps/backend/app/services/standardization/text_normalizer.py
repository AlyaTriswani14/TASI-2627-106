"""Normalisasi teks bersama `teks-v1` (fitur 003 T076; research R7, KT-132).

Dipakai sama untuk indeks BM25, kueri retrieval, embedding simulasi, dan payload:

1. NFKC, lalu huruf kecil;
2. diakritik dibuang (NFD, tanda gabung dihapus);
3. dipisah pada karakter non-alfanumerik, token kosong dibuang;
4. peta singkatan/ejaan berversi diterapkan per token (saat ini **kosong**, diisi kelak dari data
   pengembangan, bukan dikarang);
5. daftar kata fungsi Bahasa Indonesia yang tetap dibuang. Tidak ada stemming.

Glosarium P2a tidak dicampur ke normalisasi (FR-039).
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

VERSION = "teks-v1"
ABBREVIATION_FILE = (
    Path(__file__).resolve().parents[4] / "experiments" / "configs" / "peta-singkatan-teks-v1.json"
)

# Daftar tetap bagian dari versi `teks-v1`; mengubahnya berarti versi normalisasi baru.
FUNCTION_WORDS = frozenset({
    "yang", "dan", "di", "ke", "dari", "untuk", "dengan", "atau", "ini", "itu",
    "pada", "dalam", "oleh", "sebagai", "adalah", "serta", "tersebut", "juga", "akan", "bagi",
})

_TOKEN = re.compile(r"[^\W_]+")


@lru_cache(maxsize=1)
def load_abbreviations() -> dict[str, str]:
    """Peta singkatan `{dari: ke}` dari berkas berversi; kosong selama `entries` kosong."""
    config = json.loads(ABBREVIATION_FILE.read_text(encoding="utf-8"))
    if config.get("version") != VERSION:
        raise ValueError("Versi peta singkatan tidak sama dengan versi normalisasi.")
    return {str(e["dari"]).lower(): str(e["ke"]).lower() for e in config.get("entries", [])}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(text: str | None, *, abbreviations: dict[str, str] | None = None) -> list[str]:
    if not text:
        return []
    mapping = load_abbreviations() if abbreviations is None else abbreviations
    tokens: list[str] = []
    for token in _TOKEN.findall(_fold(text)):
        replaced = mapping.get(token, token)
        for part in replaced.split():
            if part not in FUNCTION_WORDS:
                tokens.append(part)
    return tokens


def normalize(text: str | None) -> str:
    return " ".join(tokenize(text))
