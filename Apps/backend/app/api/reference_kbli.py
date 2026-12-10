"""Referensi KBLI 2025 (fitur 003; kontrak §2, §4).

Semua peran yang masuk dapat membaca kamus, termasuk operator tanpa penugasan desa, karena kamus
tidak memuat data usaha. Karena itu dependensinya `current_user` saja, bukan `require_roles`.
Rute statis (`/version`, `/categories`) didaftarkan sebelum `/{code}` (T056).

Kata kunci `q` tidak dicatat di log aplikasi (FR-013, R5): log akses hanya mencatat pola rute, dan
penolakan validasi tidak pernah menyalin nilai isian.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import current_user
from app.db import get_db
from app.models.users import User
from app.models.wilayah import ReferenceVersion
from app.schemas.errors import AppError, FieldError, error_responses
from app.schemas.kbli import (
    KbliCategoriesOut,
    KbliCategoryOut,
    KbliChildItem,
    KbliDetailOut,
    KbliEntryOut,
    KbliPathItem,
    KbliSearchItem,
    KbliSearchOut,
    KbliVersionBrief,
    KbliVersionOut,
)
from app.services.standardization import kbli_search

router = APIRouter(prefix="/api/reference/kbli")

SearchLevel = Literal["SEMUA", "KATEGORI", "GOLONGAN_POKOK", "GOLONGAN", "SUBGOLONGAN", "KELOMPOK"]


def active_kbli_version(db: Session) -> ReferenceVersion:
    version = db.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )
    if version is None:
        raise AppError("KBLI_NOT_LOADED")
    return version


def _brief(version: ReferenceVersion) -> KbliVersionBrief:
    return KbliVersionBrief(
        version_label=version.version_label,
        publication=version.publication,
        pdf_match_status=version.pdf_match_status,
    )


@router.get("/version", responses=error_responses(401, 503))
def kbli_version(
    _user: User = Depends(current_user), db: Session = Depends(get_db)
) -> KbliVersionOut:
    version = active_kbli_version(db)
    return KbliVersionOut(
        version_label=version.version_label,
        publication=version.publication,
        source_filename=version.source_filename,
        source_sha256=version.source_sha256,
        entry_counts=version.entry_counts,
        pdf_match_status=version.pdf_match_status,
        pdf_matched_at=version.pdf_matched_at,
        loaded_at=version.loaded_at,
    )


@router.get("/categories", responses=error_responses(401, 503))
def kbli_categories(
    _user: User = Depends(current_user), db: Session = Depends(get_db)
) -> KbliCategoriesOut:
    version = active_kbli_version(db)
    return KbliCategoriesOut(
        version=_brief(version),
        items=[
            KbliCategoryOut(code=code, title=title, major_group_count=count)
            for code, title, count in kbli_search.categories(db, version.id)
        ],
    )


@router.get("", responses=error_responses(401, 422, 503))
def kbli_search_entries(
    q: str | None = Query(default=None, max_length=1000),
    level: SearchLevel = "SEMUA",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    _user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> KbliSearchOut:
    query = kbli_search.normalize_query(q)
    if len(query) > kbli_search.MAX_QUERY_LENGTH:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="q", message="Kata kunci paling banyak 100 karakter.")],
        )
    version = active_kbli_version(db)
    result = kbli_search.search(
        db, version.id, query=query, level=level, page=page, page_size=page_size
    )
    return KbliSearchOut(
        items=[
            KbliSearchItem(level=i.level, code=i.code, title=i.title, match=i.match,
                           snippet=i.snippet)
            for i in result.items
        ],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.get("/{code}", responses=error_responses(401, 404, 503))
def kbli_detail(
    code: str, _user: User = Depends(current_user), db: Session = Depends(get_db)
) -> KbliDetailOut:
    version = active_kbli_version(db)
    found = kbli_search.detail(db, version.id, code)
    if found is None:
        raise AppError("KBLI_NOT_FOUND")
    entry = found.entry
    return KbliDetailOut(
        entry=KbliEntryOut(
            level=entry.level, code=entry.code, title=entry.title,
            description=entry.description, book_page=entry.book_page, pdf_page=entry.pdf_page,
        ),
        path=[
            KbliPathItem(level=p.level, code=p.code, title=p.title, current=p.code == entry.code)
            for p in found.path
        ],
        children=[KbliChildItem(level=c.level, code=c.code, title=c.title)
                  for c in found.children],
        version=_brief(version),
    )
