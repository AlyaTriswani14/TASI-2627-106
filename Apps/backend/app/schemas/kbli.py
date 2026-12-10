"""Skema respons referensi KBLI (fitur 003; kontrak §2)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class KbliVersionOut(BaseModel):
    """`GET /api/reference/kbli/version` (kontrak §2.1)."""

    version_label: str
    publication: str
    source_filename: str
    source_sha256: str
    entry_counts: dict[str, int]
    pdf_match_status: str
    pdf_matched_at: datetime | None
    loaded_at: datetime


class KbliVersionBrief(BaseModel):
    """Ringkasan versi kamus pada kategori dan detail (kontrak §2.2, §2.4)."""

    version_label: str
    publication: str
    pdf_match_status: str


class KbliCategoryOut(BaseModel):
    code: str
    title: str
    major_group_count: int


class KbliCategoriesOut(BaseModel):
    """`GET /api/reference/kbli/categories` (kontrak §2.2)."""

    version: KbliVersionBrief
    items: list[KbliCategoryOut]


KbliLevel = Literal["KATEGORI", "GOLONGAN_POKOK", "GOLONGAN", "SUBGOLONGAN", "KELOMPOK"]
KbliMatch = Literal["KODE_PERSIS", "AWALAN_KODE", "JUDUL", "URAIAN"]


class KbliSearchItem(BaseModel):
    level: KbliLevel
    code: str
    title: str
    # None bila `q` kosong: daftar per tingkat berurutan kode, bukan hasil pencocokan (KT-158).
    match: KbliMatch | None
    snippet: str


class KbliSearchOut(BaseModel):
    """`GET /api/reference/kbli` (kontrak §2.3)."""

    items: list[KbliSearchItem]
    total: int
    page: int
    page_size: int


class KbliEntryOut(BaseModel):
    level: KbliLevel
    code: str
    title: str
    description: str
    # Teks digit (KT-147 pilihan (a)).
    book_page: str
    pdf_page: str


class KbliPathItem(BaseModel):
    level: KbliLevel
    code: str
    title: str
    current: bool = False


class KbliChildItem(BaseModel):
    level: KbliLevel
    code: str
    title: str


class KbliDetailOut(BaseModel):
    """`GET /api/reference/kbli/{code}` (kontrak §2.4). Tanpa risiko/perizinan/konversi."""

    entry: KbliEntryOut
    path: list[KbliPathItem]
    children: list[KbliChildItem]
    version: KbliVersionBrief
