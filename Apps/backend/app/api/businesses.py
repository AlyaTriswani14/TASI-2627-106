"""Endpoint usaha (contracts/api.md §3.4): daftar, detail, tambah, ubah, ubah status.

Setiap akses melewati `auth/access.py` (research R6). Urutan pemeriksaan tulis: sesi (401) →
peran (403) → objek dan desa (404) → validasi (422) → revisi (409). Objek dan desa diperiksa di
dependensi `_writable_business`, yang diselesaikan FastAPI sebelum isi permintaan divalidasi,
sehingga record desa lain tetap 404 identik walaupun isinya tidak valid. Header `Idempotency-Key`
wajib; penyimpanan kuncinya ditambahkan pada T070.
"""

import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.access import load_business, scope_businesses
from app.auth.dependencies import OPERATOR, STAFF, require_roles
from app.db import get_db
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.users import User
from app.models.wilayah import District, Village
from app.schemas.businesses import (
    BusinessDetail,
    BusinessInput,
    BusinessListOut,
    BusinessUpdateInput,
    StatusChangeInput,
    detail,
    list_item,
)
from app.services import businesses as service

router = APIRouter(prefix="/api/businesses")

_NIK = re.compile(r"\d{16}")
read_access = require_roles(OPERATOR, STAFF)
write_access = require_roles(OPERATOR)
# UUID dibuat frontend sekali per tindakan simpan dan dipakai ulang saat diulang (research R8).
IdempotencyKey = Header(alias="Idempotency-Key")


def _like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _base_query():
    return (
        select(Business, BusinessIdentity, Village.name, District.name)
        .outerjoin(BusinessIdentity, BusinessIdentity.business_id == Business.id)
        .join(Village, Village.code == Business.village_code)
        .join(District, District.code == Business.district_code)
    )


def _detail_response(db: Session, business_id: uuid.UUID) -> BusinessDetail:
    business, identity, village_name, district_name = db.execute(
        _base_query().where(Business.id == business_id)
    ).one()
    verifier = db.get(User, business.verified_by) if business.verified_by else None
    return detail(business, identity, village_name, district_name, verifier)


def _writable_business(
    business_id: uuid.UUID,
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> Business:
    return load_business(db, user, business_id, write=True)


@router.get("")
def list_businesses(
    q: str | None = None,
    status: Literal["AKTIF", "BERHENTI", "PINDAH"] | None = None,
    district_code: str | None = None,
    village_code: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(read_access),
    db: Session = Depends(get_db),
) -> BusinessListOut:
    stmt = scope_businesses(_base_query(), user)
    term = (q or "").strip()
    if _NIK.fullmatch(term):
        stmt = stmt.where(BusinessIdentity.nik == term)
    elif term:
        pattern = _like_pattern(term)
        stmt = stmt.where(
            or_(
                BusinessIdentity.owner_name.ilike(pattern, escape="\\"),
                Business.business_name.ilike(pattern, escape="\\"),
            )
        )
    if status:
        stmt = stmt.where(Business.operational_status == status)
    # Filter wilayah hanya untuk staf; operator selalu dibatasi pada desanya.
    if user.role == STAFF:
        if district_code:
            stmt = stmt.where(Business.district_code == district_code)
        if village_code:
            stmt = stmt.where(Business.village_code == village_code)

    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.execute(
        stmt.order_by(Business.created_at.desc(), Business.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return BusinessListOut(
        items=[list_item(*row) for row in rows], page=page, page_size=page_size, total=total or 0
    )


@router.get("/{business_id}")
def get_business(
    business_id: uuid.UUID,
    user: User = Depends(read_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    business = load_business(db, user, business_id, write=False)
    return _detail_response(db, business.id)


@router.post("", status_code=201)
def create_business(
    payload: BusinessInput,
    _idempotency_key: uuid.UUID = IdempotencyKey,
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    business = service.create_business(db, user, payload)
    return _detail_response(db, business.id)


@router.put("/{business_id}")
def update_business(
    payload: BusinessUpdateInput,
    _idempotency_key: uuid.UUID = IdempotencyKey,
    business: Business = Depends(_writable_business),
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    service.update_business(db, user, business, payload)
    return _detail_response(db, business.id)


@router.post("/{business_id}/status")
def change_status(
    payload: StatusChangeInput,
    _idempotency_key: uuid.UUID = IdempotencyKey,
    business: Business = Depends(_writable_business),
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    service.change_status(db, user, business, payload)
    return _detail_response(db, business.id)
