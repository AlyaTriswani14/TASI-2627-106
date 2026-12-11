"""Pencarian, kategori, dan detail kamus KBLI 2025 aktif (fitur 003 T055; R5–R6, KT-130/KT-131).

Pencarian memakai SQL berperingkat empat lapis atas versi aktif:

0. ``KODE_PERSIS`` — kode sama dengan kata kunci berbentuk kode;
1. ``AWALAN_KODE`` — kode diawali kata kunci berbentuk kode;
2. ``JUDUL`` — judul memuat kata kunci;
3. ``URAIAN`` — uraian memuat kata kunci.

Di dalam satu peringkat hasil diurutkan menurut tingkat lalu kode. Kata kunci (`q`) tidak pernah
ditulis ke log mana pun (FR-013); modul ini sengaja tidak memakai logger.
"""

import re
import unicodedata
import uuid
from dataclasses import dataclass

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.orm import Session

from app.models.kbli import KBLI_LEVELS, KbliEntry

SEARCH_LEVELS = ("SEMUA", *KBLI_LEVELS)
MAX_QUERY_LENGTH = 100
SNIPPET_RADIUS = 80
ELLIPSIS = "…"

_CODE_QUERY = re.compile(r"^(?:[a-v]|\d{1,5})$")
_EDGE_PUNCT = re.compile(r"^[\W_]+|[\W_]+$")
_SPACES = re.compile(r"\s+")
_MATCH_NAMES = ("KODE_PERSIS", "AWALAN_KODE", "JUDUL", "URAIAN")


def normalize_query(raw: str | None) -> str:
    """NFKC, huruf kecil, spasi dirapatkan, dan tanda baca di kedua tepi dibuang (R5)."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFKC", raw).lower()
    text = _SPACES.sub(" ", text).strip()
    return _EDGE_PUNCT.sub("", text).strip()


def is_code_query(query: str) -> bool:
    return bool(_CODE_QUERY.match(query))


def normalize_code(raw: str) -> str:
    """Kode detail dicocokkan apa adanya; hanya huruf kategori yang dijadikan kapital."""
    code = raw.strip()
    return code.upper() if len(code) == 1 and code.isalpha() else code


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def make_snippet(text: str, query: str | None) -> str:
    """Potongan ±80 karakter di sekitar kecocokan pertama; tanpa kecocokan, awal teks."""
    flat = _SPACES.sub(" ", text or "").strip()
    if not flat:
        return ""
    index = flat.lower().find(query) if query else -1
    if index < 0:
        start, end = 0, min(len(flat), SNIPPET_RADIUS * 2)
    else:
        start = max(0, index - SNIPPET_RADIUS)
        end = min(len(flat), index + len(query) + SNIPPET_RADIUS)
    snippet = flat[start:end].strip()
    if start > 0:
        snippet = ELLIPSIS + snippet
    if end < len(flat):
        snippet = snippet + ELLIPSIS
    return snippet


@dataclass(frozen=True)
class SearchItem:
    level: str
    code: str
    title: str
    # None bila tanpa kata kunci (daftar per tingkat, bukan hasil pencocokan).
    match: str | None
    snippet: str


@dataclass(frozen=True)
class SearchPage:
    items: list[SearchItem]
    total: int
    page: int
    page_size: int


def _level_rank(column):
    return case({level: i for i, level in enumerate(KBLI_LEVELS)}, value=column)


def search(
    session: Session, version_id: uuid.UUID, *, query: str, level: str, page: int, page_size: int
) -> SearchPage:
    """`query` sudah dinormalisasi (`normalize_query`). Kosong = semua entri tingkat terpilih."""
    conditions = [KbliEntry.version_id == version_id]
    if level != "SEMUA":
        conditions.append(KbliEntry.level == level)
    columns = [KbliEntry.level, KbliEntry.code, KbliEntry.title, KbliEntry.description]

    if not query:
        # Tanpa kata kunci: semua entri tingkat terpilih, berurutan kode (kontrak §2.3).
        where = and_(*conditions)
        total = session.scalar(select(func.count()).select_from(KbliEntry).where(where)) or 0
        rows = session.execute(
            select(*columns, literal(-1).label("rank"))
            .where(where)
            .order_by(KbliEntry.code)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    else:
        pattern = f"%{_escape_like(query)}%"
        # COLLATE "C": ILIKE hanya melipat huruf ASCII. Kamus KBLI 2025 resmi tidak memuat huruf
        # non-ASCII (hanya tanda baca seperti — “ ” •), jadi hasilnya sama dengan ILIKE bawaan,
        # tetapi ±10× lebih cepat di Laragon (locale Windows) (KT-159).
        in_title = KbliEntry.title.collate("C").ilike(pattern, escape="\\")
        in_description = KbliEntry.description.collate("C").ilike(pattern, escape="\\")
        if is_code_query(query):
            code = query.upper()
            exact = KbliEntry.code == code
            prefix = KbliEntry.code.like(f"{_escape_like(code)}%", escape="\\")
            rank = case(
                (exact, 0), (prefix, 1), (in_title, 2), (in_description, 3), else_=None
            )
        else:
            rank = case((in_title, 2), (in_description, 3), else_=None)
        # ILIKE atas ±1,3 MB uraian adalah bagian termahal. CTE MATERIALIZED
        # memastikan peringkat dihitung sekali per baris (bukan di WHERE, ORDER BY, dan COUNT),
        # dan `count(*) OVER ()` memberi total pada kueri yang sama (SC-004).
        ranked = (
            select(*columns, rank.label("rank")).where(and_(*conditions))
            .cte("ranked").prefix_with("MATERIALIZED")
        )
        rows = session.execute(
            select(ranked, func.count().over().label("total"))
            .where(ranked.c.rank.is_not(None))
            .order_by(ranked.c.rank, _level_rank(ranked.c.level), ranked.c.code)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        if rows:
            total = rows[0].total
        else:
            total = session.scalar(
                select(func.count()).select_from(ranked).where(ranked.c.rank.is_not(None))
            ) or 0

    items: list[SearchItem] = []
    for row in rows:
        if row.rank < 0:
            match, snippet = None, make_snippet(row.description, None)
        else:
            match = _MATCH_NAMES[row.rank]
            source = row.title if match == "JUDUL" else row.description
            snippet = make_snippet(source, query if match in {"JUDUL", "URAIAN"} else None)
        items.append(SearchItem(row.level, row.code, row.title, match, snippet))
    return SearchPage(items=items, total=total, page=page, page_size=page_size)


def categories(session: Session, version_id: uuid.UUID) -> list[tuple[str, str, int]]:
    """22 kategori A–V beserta jumlah golongan pokok, berurutan kode."""
    major = (
        select(KbliEntry.parent_code, func.count().label("n"))
        .where(KbliEntry.version_id == version_id, KbliEntry.level == "GOLONGAN_POKOK")
        .group_by(KbliEntry.parent_code)
        .subquery()
    )
    rows = session.execute(
        select(KbliEntry.code, KbliEntry.title, func.coalesce(major.c.n, 0))
        .outerjoin(major, major.c.parent_code == KbliEntry.code)
        .where(KbliEntry.version_id == version_id, KbliEntry.level == "KATEGORI")
        .order_by(KbliEntry.code)
    ).all()
    return [(code, title, int(count)) for code, title, count in rows]


@dataclass(frozen=True)
class Detail:
    entry: KbliEntry
    path: list[KbliEntry]
    children: list[KbliEntry]


def detail(session: Session, version_id: uuid.UUID, raw_code: str) -> Detail | None:
    """Entri, rantai kategori → … → entri dari `parent_code`, dan turunan langsung (R6)."""
    code = normalize_code(raw_code)
    entry = session.scalar(
        select(KbliEntry).where(KbliEntry.version_id == version_id, KbliEntry.code == code)
    )
    if entry is None:
        return None
    path = [entry]
    current = entry
    while current.parent_code is not None:
        parent = session.scalar(
            select(KbliEntry).where(
                KbliEntry.version_id == version_id, KbliEntry.code == current.parent_code
            )
        )
        if parent is None:  # pragma: no cover - dicegah FK komposit (data-model §2)
            break
        path.append(parent)
        current = parent
    path.reverse()
    children = list(
        session.scalars(
            select(KbliEntry)
            .where(KbliEntry.version_id == version_id, KbliEntry.parent_code == entry.code)
            .order_by(KbliEntry.code)
        )
    )
    return Detail(entry=entry, path=path, children=children)
