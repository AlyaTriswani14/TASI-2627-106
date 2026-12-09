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

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.access import load_business, require_staff, scope_businesses
from app.auth.dependencies import OPERATOR, STAFF, require_roles
from app.db import get_db
from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.imports import ImportBatch, ImportRow
from app.models.rules import RuleVersion
from app.models.users import User
from app.models.wilayah import District, Village
from app.schemas.businesses import (
    ActorRef,
    AuditActor,
    AuditChange,
    AuditEventItem,
    AuditEventListOut,
    AuditIdentityChange,
    AuditRedactedChange,
    AuditValueChange,
    BusinessDetail,
    BusinessInput,
    BusinessListOut,
    BusinessUpdateInput,
    DuplicateCandidate,
    DuplicateCheckListOut,
    ImportProvenance,
    ImportProvenanceStaff,
    StatusChangeInput,
    detail,
    list_item,
)
from app.schemas.errors import error_responses
from app.schemas.imports import ImportSourceOut
from app.schemas.scale import ScaleResult, stored_scale
from app.services import audit as audit_service
from app.services import businesses as service
from app.services import duplicates as duplicates_service
from app.services import idempotency
from app.services.imports import batches as imports_service
from app.services.quality.findings import finding_message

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


def _provenance(db: Session, business: Business, user: User):
    """Asal impor sesuai peran (contracts 002 §2): rincian batch hanya untuk staf."""
    if business.data_origin != "IMPOR" or business.import_row_id is None:
        return None
    row = db.get(ImportRow, business.import_row_id)
    batch = db.get(ImportBatch, business.import_batch_id)
    base = {
        "imported_at": batch.committed_at or business.created_at,
        "row_number": row.row_number,
        "incomplete": business.import_incomplete,
        "findings": [
            {"field": f["field"], "code": f["code"], "message": finding_message(f["code"])}
            for f in row.findings or []
        ],
    }
    if user.role != STAFF:
        return ImportProvenance(**base)
    importer = db.get(User, batch.committed_by) if batch.committed_by else None
    return ImportProvenanceStaff(
        **base,
        batch_id=batch.id,
        sheet_name=batch.sheet_name,
        file_name=batch.file_name,
        imported_by=(
            ActorRef(id=importer.id, display_name=importer.display_name) if importer else None
        ),
    )


def _scale(db: Session, business: Business) -> ScaleResult | None:
    """ScaleResult dari kolom tersimpan; versi aturan dibaca lewat identity map sesi."""
    rule_id = business.scale_rule_version_id
    return stored_scale(business, db.get(RuleVersion, rule_id) if rule_id else None)


def _detail_response(db: Session, business_id: uuid.UUID, user: User) -> BusinessDetail:
    business, identity, village_name, district_name = db.execute(
        _base_query().where(Business.id == business_id)
    ).one()
    verifier = db.get(User, business.verified_by) if business.verified_by else None
    return detail(
        business, identity, village_name, district_name, verifier,
        provenance=_provenance(db, business, user),
        capital_source_text=business.capital_source_text if user.role == STAFF else None,
        scale=_scale(db, business),
    )


def _writable_business(
    business_id: uuid.UUID,
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> Business:
    return load_business(db, user, business_id, write=True)


@router.get("", responses=error_responses(401, 403, 422))
def list_businesses(
    q: str | None = None,
    status: Literal["AKTIF", "BERHENTI", "PINDAH"] | None = None,
    district_code: str | None = None,
    village_code: str | None = None,
    data_origin: Literal["ISIAN_FORMULIR", "DATA_AWAL_SINTETIS", "IMPOR"] | None = None,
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
    if data_origin:
        stmt = stmt.where(Business.data_origin == data_origin)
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
        items=[list_item(*row, scale=_scale(db, row[0])) for row in rows],
        page=page,
        page_size=page_size,
        total=total or 0,
    )


@router.get("/{business_id}", responses=error_responses(401, 403, 404, 422))
def get_business(
    business_id: uuid.UUID,
    user: User = Depends(read_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    business = load_business(db, user, business_id, write=False)
    return _detail_response(db, business.id, user)


@router.post("", status_code=201, responses=error_responses(401, 403, 409, 422, 503))
def create_business(
    payload: BusinessInput,
    response: Response,
    idempotency_key: uuid.UUID = IdempotencyKey,
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    business_id, status_code = idempotency.execute_idempotent(
        db,
        user_id=user.id,
        key=idempotency_key,
        operation="POST /api/businesses",
        digest=idempotency.request_hash(payload),
        response_status=201,
        action=lambda: service.create_business(db, user, payload, commit=False),
    )
    response.status_code = status_code
    loaded = load_business(db, user, business_id, write=False)
    return _detail_response(db, loaded.id, user)


@router.put("/{business_id}", responses=error_responses(401, 403, 404, 409, 422, 503))
def update_business(
    payload: BusinessUpdateInput,
    response: Response,
    idempotency_key: uuid.UUID = IdempotencyKey,
    business: Business = Depends(_writable_business),
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    business_id, status_code = idempotency.execute_idempotent(
        db,
        user_id=user.id,
        key=idempotency_key,
        operation="PUT /api/businesses/{business_id}",
        digest=idempotency.request_hash(payload, target_id=business.id),
        response_status=200,
        action=lambda: service.update_business(db, user, business, payload, commit=False),
    )
    response.status_code = status_code
    return _detail_response(db, business_id, user)


@router.post("/{business_id}/status", responses=error_responses(401, 403, 404, 409, 422, 503))
def change_status(
    payload: StatusChangeInput,
    response: Response,
    idempotency_key: uuid.UUID = IdempotencyKey,
    business: Business = Depends(_writable_business),
    user: User = Depends(write_access),
    db: Session = Depends(get_db),
) -> BusinessDetail:
    business_id, status_code = idempotency.execute_idempotent(
        db,
        user_id=user.id,
        key=idempotency_key,
        operation="POST /api/businesses/{business_id}/status",
        digest=idempotency.request_hash(payload, target_id=business.id),
        response_status=200,
        action=lambda: service.change_status(db, user, business, payload, commit=False),
    )
    response.status_code = status_code
    return _detail_response(db, business_id, user)


def _to_audit_change(entry: dict) -> AuditChange:
    if entry.get("identity"):
        return AuditIdentityChange(**entry)
    if entry.get("redacted"):
        return AuditRedactedChange(**entry)
    return AuditValueChange(**entry)


@router.get("/{business_id}/audit-events", responses=error_responses(401, 403, 404, 422))
def list_audit_events(
    business_id: uuid.UUID,
    user: User = Depends(read_access),
    db: Session = Depends(get_db),
) -> AuditEventListOut:
    business = load_business(db, user, business_id, write=False)
    rows = db.execute(
        select(AuditEvent, User.display_name)
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
        .where(AuditEvent.business_id == business.id)
        .order_by(AuditEvent.occurred_at.asc(), AuditEvent.id.asc())
    ).all()
    items = [
        AuditEventItem(
            id=event.id,
            action=event.action,
            action_label=audit_service.action_label(event.action),
            actor=AuditActor(
                **audit_service.actor_info(event.actor_kind, event.actor_user_id, actor_name)
            ),
            occurred_at=event.occurred_at,
            revision_before=event.revision_before,
            revision_after=event.revision_after,
            changes=[
                _to_audit_change(ch) for ch in audit_service.format_changes(event.changes)
            ],
            reason=event.reason,
            reason_label=audit_service.reason_label(event.reason),
        )
        for event, actor_name in rows
    ]
    return AuditEventListOut(items=items)


@router.get("/{business_id}/duplicate-checks", responses=error_responses(401, 403, 404, 422))
def get_duplicate_checks(
    business_id: uuid.UUID,
    user: User = Depends(read_access),
    db: Session = Depends(get_db),
) -> DuplicateCheckListOut:
    business = load_business(db, user, business_id, write=False)
    identity = db.get(BusinessIdentity, business.id)
    candidates = duplicates_service.find_candidates(
        db,
        village_code=business.village_code,
        nik=identity.nik if identity else None,
        owner_name=identity.owner_name if identity else None,
        business_name=business.business_name,
        exclude_business_id=business.id,
    )
    return DuplicateCheckListOut(items=[DuplicateCandidate(**c) for c in candidates])


@router.get("/{business_id}/import-source", responses=error_responses(401, 403, 404, 422))
def get_import_source(
    business_id: uuid.UUID,
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ImportSourceOut:
    """Nilai sumber baris impor (contracts 002 §3.2, FR-014, FR-030): hanya staf dinas."""
    return imports_service.import_source(db, business_id)
