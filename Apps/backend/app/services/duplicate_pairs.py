"""Antrean pasangan duplikat dan penandaan staf (contracts 002 §3.3; FR-019, R11; T072).

Pasangan berasal dari keputusan "lanjut" operator (`FORMULIR`, fitur 001) dan staf saat impor
(`IMPOR`). Penandaan staf adalah lapisan terpisah: keputusan awal tidak berubah, usaha dan identitas
tidak pernah diubah, digabung, atau dihapus. Penandaan mengunci baris `duplicate_reviews`
(`FOR UPDATE`), memeriksa `expected_version`, menaikkan versi, menyisipkan riwayat append-only, dan
mencatat audit `DUPLICATE_PAIR_MARKED` (hanya status lama/baru).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.models.businesses import Business
from app.models.duplicates import MARKING_REASONS_BY_STATUS, DuplicateReview, DuplicateStaffMarking
from app.models.identity import BusinessIdentity
from app.models.users import User
from app.models.wilayah import District, Village
from app.schemas.duplicate_pairs import (
    STAFF_STATUS_LABELS,
    BusinessSummary,
    DuplicatePairDetail,
    DuplicatePairItem,
    MarkingInput,
    MarkingOut,
    PairVillage,
)
from app.schemas.errors import AppError, FieldError
from app.services import audit as audit_service
from app.services import idempotency


def _summary(db: Session, business_id: uuid.UUID) -> BusinessSummary:
    business = db.get(Business, business_id)
    identity = db.get(BusinessIdentity, business_id)
    return BusinessSummary(
        id=business.id,
        owner_name=identity.owner_name if identity else None,
        business_name=business.business_name,
        business_type_raw=business.business_type_raw,
        data_origin=business.data_origin,
    )


def _village(db: Session, business_id: uuid.UUID) -> PairVillage:
    business = db.get(Business, business_id)
    village = db.get(Village, business.village_code)
    district = db.get(District, business.district_code)
    return PairVillage(
        code=business.village_code,
        name=village.name if village else None,
        district_code=business.district_code,
        district_name=district.name if district else None,
    )


def _item_fields(db: Session, review: DuplicateReview) -> dict:
    return {
        "id": review.id,
        "source": review.source,
        "match_reasons": list(review.match_reasons),
        "staff_status": review.staff_status,
        "staff_status_label": STAFF_STATUS_LABELS[review.staff_status],
        "staff_status_version": review.staff_status_version,
        "village": _village(db, review.business_id),
        "business": _summary(db, review.business_id),
        "candidate": _summary(db, review.candidate_business_id),
        "created_at": review.decided_at,
    }


def list_pairs(
    db: Session,
    *,
    district_code: str | None,
    village_code: str | None,
    statuses: list[str],
    source: str | None,
    page: int,
    page_size: int,
) -> tuple[list[DuplicatePairItem], int]:
    owner = aliased(Business)
    stmt = select(DuplicateReview).join(owner, owner.id == DuplicateReview.business_id)
    if district_code:
        stmt = stmt.where(owner.district_code == district_code)
    if village_code:
        stmt = stmt.where(owner.village_code == village_code)
    if statuses:
        stmt = stmt.where(DuplicateReview.staff_status.in_(statuses))
    if source:
        stmt = stmt.where(DuplicateReview.source == source)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    reviews = db.scalars(
        stmt.order_by(DuplicateReview.decided_at.desc(), DuplicateReview.id)
        .limit(page_size).offset((page - 1) * page_size)
    ).all()
    return [DuplicatePairItem(**_item_fields(db, r)) for r in reviews], total


def _get(db: Session, pair_id: uuid.UUID, *, lock: bool = False) -> DuplicateReview:
    stmt = select(DuplicateReview).where(DuplicateReview.id == pair_id)
    if lock:
        stmt = stmt.with_for_update()
    review = db.scalar(stmt)
    if review is None:
        raise AppError.not_found(reason="pasangan_tidak_ada")
    return review


def pair_detail(db: Session, pair_id: uuid.UUID) -> DuplicatePairDetail:
    review = _get(db, pair_id)
    markings = db.scalars(
        select(DuplicateStaffMarking)
        .where(DuplicateStaffMarking.duplicate_review_id == review.id)
        .order_by(DuplicateStaffMarking.version)
    ).all()
    deciders = {u.id: u.display_name for u in db.scalars(
        select(User).where(User.id.in_({m.decided_by for m in markings}))
    )} if markings else {}
    return DuplicatePairDetail(
        **_item_fields(db, review),
        markings=[
            MarkingOut(
                version=m.version,
                status=m.status,
                status_label=STAFF_STATUS_LABELS[m.status],
                reason=m.reason,
                reason_label=audit_service.reason_label(m.reason),
                decided_by={"display_name": deciders.get(m.decided_by, "")},
                decided_at=m.decided_at,
            )
            for m in markings
        ],
        decision=review.decision,
        decided_at=review.decided_at,
        continue_reason=review.continue_reason,
        continue_reason_label=audit_service.reason_label(review.continue_reason),
        has_operator_explanation=bool(review.explanation),
    )


def _apply_marking(db: Session, user: User, pair_id: uuid.UUID,
                   payload: MarkingInput) -> DuplicateReview:
    review = _get(db, pair_id, lock=True)
    if review.staff_status_version != payload.expected_version:
        raise AppError("REVISION_CONFLICT")
    old_status = review.staff_status
    review.staff_status = payload.status
    review.staff_status_version += 1
    review.staff_updated_at = func.now()
    db.add(DuplicateStaffMarking(
        duplicate_review_id=review.id,
        version=review.staff_status_version,
        status=payload.status,
        reason=payload.reason,
        decided_by=user.id,
    ))
    audit_service.record_pair_event(
        db, duplicate_review_id=review.id, actor_user_id=user.id,
        old_status=old_status, new_status=payload.status, reason=payload.reason,
    )
    db.flush()
    return review


def mark_pair(db: Session, user: User, pair_id: uuid.UUID, payload: MarkingInput,
              key: uuid.UUID) -> DuplicatePairDetail:
    """Satu penandaan per `Idempotency-Key`; pengulangan mengembalikan pasangan terbaru."""
    if payload.reason not in MARKING_REASONS_BY_STATUS[payload.status]:
        raise AppError("VALIDATION_ERROR", fields=[FieldError(
            field="reason", message="Alasan tidak sesuai dengan status yang dipilih."
        )])
    idempotency.execute_idempotent(
        db,
        user_id=user.id,
        key=key,
        operation=idempotency.DUPLICATE_MARKING,
        digest=idempotency.request_hash(payload, target_id=pair_id),
        response_status=200,
        action=lambda: _apply_marking(db, user, pair_id, payload),
    )
    return pair_detail(db, pair_id)
