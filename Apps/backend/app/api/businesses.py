"""GET /api/businesses dan GET /api/businesses/{id} (contracts/api.md §3.4).

Setiap akses melewati `auth/access.py` (research R6). Endpoint tulis ditambahkan pada T057–T058.
"""

import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.access import load_business, scope_businesses
from app.auth.dependencies import OPERATOR, STAFF, require_roles
from app.db import get_db
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.users import User
from app.models.wilayah import District, Village
from app.schemas.businesses import BusinessDetail, BusinessListOut, detail, list_item

router = APIRouter(prefix="/api/businesses")

_NIK = re.compile(r"\d{16}")
read_access = require_roles(OPERATOR, STAFF)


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
    _business, identity, village_name, district_name = db.execute(
        _base_query().where(Business.id == business.id)
    ).one()
    verifier = db.get(User, business.verified_by) if business.verified_by else None
    return detail(business, identity, village_name, district_name, verifier)
