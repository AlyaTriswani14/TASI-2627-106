"""Usulan dan validasi pemetaan kolom ke atribut acuan (research R4; FR-003–FR-005; T037).

Header dinormalisasi seperti kunci identitas (NFKC, huruf kecil, hanya huruf dan angka) lalu
dicocokkan **persis** dengan sinonim di `app/reference/import_header_synonyms.json`; tidak ada
pencocokan kabur. Bila dua kolom cocok ke satu atribut, hanya kolom pertama yang diusulkan dan kolom
lainnya ditandai agar staf memilih sendiri.
"""

import json
from functools import lru_cache
from pathlib import Path

from app.schemas.errors import FieldError
from app.services.quality.identity_keys import identity_key

SYNONYMS_FILE = Path(__file__).resolve().parents[2] / "reference" / "import_header_synonyms.json"

# Sebelas atribut acuan Tabel 3.2 proposal (data-model 002 §11), urutan tetap.
ATTRIBUTE_KEYS = (
    "no", "owner_name", "nik", "address", "village", "district", "business_type", "nib",
    "capital", "phone", "note",
)
REQUIRED_MAPPING = ("village", "district")
ATTRIBUTE_LABELS = {
    "no": "No",
    "owner_name": "Nama Pengusaha",
    "nik": "NIK",
    "address": "Alamat",
    "village": "Desa",
    "district": "Kecamatan",
    "business_type": "Jenis Usaha",
    "nib": "NIB",
    "capital": "Jumlah Modal Usaha",
    "phone": "No. Telpon",
    "note": "Keterangan",
}


@lru_cache
def load_synonyms() -> dict:
    return json.loads(SYNONYMS_FILE.read_text(encoding="utf-8"))


def synonyms_version() -> str:
    return load_synonyms()["version"]


def normalize_header(header: str | None) -> str:
    return identity_key(header) or ""


def _attribute_for(header: str | None) -> str | None:
    normalized = normalize_header(header)
    if not normalized:
        return None
    for attribute, names in load_synonyms()["synonyms"].items():
        if normalized in names:
            return attribute
    return None


def suggest_mapping(columns: list[dict]) -> tuple[dict[str, str], list[str]]:
    """`({atribut: kolom}, [kolom yang cocok ke atribut yang sudah diusulkan])`."""
    mapping: dict[str, str] = {}
    duplicates: list[str] = []
    for column in columns:
        attribute = _attribute_for(column.get("header"))
        if attribute is None:
            continue
        if attribute in mapping:
            duplicates.append(column["key"])
        else:
            mapping[attribute] = column["key"]
    return mapping, duplicates


def validate_mapping(mapping: dict[str, str], column_keys: list[str]) -> list[FieldError]:
    """Galat per atribut `mapping.<atribut>`; daftar kosong bila pemetaan sah."""
    errors: list[FieldError] = []
    known_columns = set(column_keys)
    used: set[str] = set()
    for attribute in REQUIRED_MAPPING:
        if not mapping.get(attribute):
            errors.append(FieldError(field=f"mapping.{attribute}",
                                     message="Atribut ini wajib dipetakan ke satu kolom."))
    for attribute in ATTRIBUTE_KEYS:
        column = mapping.get(attribute)
        if not column:
            continue
        if column not in known_columns:
            errors.append(FieldError(field=f"mapping.{attribute}",
                                     message="Kolom tidak ada pada baris header yang dipilih."))
        elif column in used:
            errors.append(FieldError(field=f"mapping.{attribute}",
                                     message="Satu kolom hanya dapat dipetakan ke satu atribut."))
        else:
            used.add(column)
    for attribute in mapping:
        if attribute not in ATTRIBUTE_KEYS:
            errors.append(FieldError(field=f"mapping.{attribute}",
                                     message="Atribut tidak dikenal."))
    return errors
