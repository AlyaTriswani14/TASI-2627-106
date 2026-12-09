"""Endpoint pasangan duplikat khusus staf dinas (contracts 002 §3.3; FR-019, FR-029; T072).

`require_staff` diselesaikan sebelum objek dicari: operator desa dan pimpinan mendapat 403 identik
baik pasangan ada maupun tidak. Log hanya memuat UUID dan status, tanpa nama atau NIK.
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.auth.access import require_staff
from app.db import get_db
from app.logging_config import log_event
from app.models.users import User
from app.schemas.duplicate_pairs import (
    DuplicatePairDetail,
    DuplicatePairPage,
    MarkingInput,
)
from app.schemas.errors import error_responses
from app.services import duplicate_pairs as service

router = APIRouter(prefix="/api/duplicate-pairs")
StaffStatus = Literal["BELUM_DITINJAU", "USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"]


@router.get("", responses=error_responses(401, 403, 422))
def list_pairs(
    district_code: str | None = Query(None, max_length=20),
    village_code: str | None = Query(None, max_length=20),
    staff_status: list[StaffStatus] = Query(default=[]),
    source: Literal["FORMULIR", "IMPOR"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> DuplicatePairPage:
    items, total = service.list_pairs(
        db, district_code=district_code, village_code=village_code,
        statuses=list(staff_status), source=source, page=page, page_size=page_size,
    )
    return DuplicatePairPage(items=items, page=page, page_size=page_size, total=total)


@router.get("/{pair_id}", responses=error_responses(401, 403, 404, 422))
def get_pair(
    pair_id: uuid.UUID,
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> DuplicatePairDetail:
    return service.pair_detail(db, pair_id)


@router.post("/{pair_id}/markings", responses=error_responses(401, 403, 404, 409, 422, 503))
def mark_pair(
    pair_id: uuid.UUID,
    payload: MarkingInput,
    idempotency_key: uuid.UUID = Header(alias="Idempotency-Key"),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> DuplicatePairDetail:
    detail = service.mark_pair(db, user, pair_id, payload, idempotency_key)
    log_event("duplicate_pair_marked", pair_id=pair_id, version=detail.staff_status_version)
    return detail
