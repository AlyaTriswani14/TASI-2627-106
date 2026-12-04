"""Deteksi dan peninjauan duplikat dalam desa (FR-018–FR-020, research R15, KT-17)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.businesses import Business
from app.models.duplicates import DuplicateReview
from app.models.identity import BusinessIdentity
from app.schemas.businesses import DuplicateAck
from app.schemas.errors import AppError, FieldError
from app.services.audit import record_event

BLANK_EXPLANATION_MESSAGE = "Penjelasan wajib diisi sebelum melanjutkan."


def normalize_name(value: str | None) -> str | None:
    """Huruf kecil dan semua spasi dihapus; nilai kosong menjadi None (research R15, KT-17)."""
    if not value:
        return None
    cleaned = "".join(value.lower().split())
    return cleaned or None


def _explained_ids(db: Session, business_id: uuid.UUID) -> set[uuid.UUID]:
    """ID kandidat yang sudah memiliki keputusan `duplicate_reviews` pada arah mana pun."""
    forward = set(
        db.scalars(
            select(DuplicateReview.candidate_business_id).where(
                DuplicateReview.business_id == business_id
            )
        )
    )
    backward = set(
        db.scalars(
            select(DuplicateReview.business_id).where(
                DuplicateReview.candidate_business_id == business_id
            )
        )
    )
    return forward | backward


def find_candidates(
    db: Session,
    *,
    village_code: str,
    nik: str | None,
    owner_name: str | None,
    business_name: str | None,
    exclude_business_id: uuid.UUID | None = None,
) -> list[dict]:
    """Cari kandidat duplikat di desa yang sama dari NIK atau nama ternormalisasi."""
    nik_clean = nik.strip() if nik else None
    owner_norm = normalize_name(owner_name)
    biz_norm = normalize_name(business_name)
    check_names = bool(owner_norm and biz_norm)
    if not nik_clean and not check_names:
        return []

    stmt = (
        select(Business, BusinessIdentity)
        .join(BusinessIdentity, BusinessIdentity.business_id == Business.id)
        .where(Business.village_code == village_code)
    )
    if exclude_business_id is not None:
        excluded = _explained_ids(db, exclude_business_id) | {exclude_business_id}
        stmt = stmt.where(Business.id.notin_(excluded))

    if nik_clean and check_names:
        stmt = stmt.where(
            (BusinessIdentity.nik == nik_clean)
            | (
                (BusinessIdentity.owner_name_norm == owner_norm)
                & (Business.business_name_norm == biz_norm)
            )
        )
    elif nik_clean:
        stmt = stmt.where(BusinessIdentity.nik == nik_clean)
    else:
        stmt = stmt.where(
            (BusinessIdentity.owner_name_norm == owner_norm)
            & (Business.business_name_norm == biz_norm)
        )

    rows = db.execute(stmt.order_by(Business.created_at.asc(), Business.id.asc())).all()
    candidates: list[dict] = []
    for biz, identity in rows:
        reasons: list[str] = []
        if nik_clean and identity.nik == nik_clean:
            reasons.append("NIK_SAMA")
        if (
            check_names
            and identity.owner_name_norm == owner_norm
            and biz.business_name_norm == biz_norm
        ):
            reasons.append("NAMA_SAMA")
        candidates.append(
            {
                "id": str(biz.id),
                "business_name": biz.business_name,
                "owner_name": identity.owner_name,
                "business_type_raw": biz.business_type_raw,
                "match_reasons": reasons,
            }
        )
    return candidates


def review_or_raise(
    db: Session,
    *,
    village_code: str,
    nik: str | None,
    owner_name: str | None,
    business_name: str | None,
    duplicate_ack: DuplicateAck | None,
    exclude_business_id: uuid.UUID | None = None,
) -> list[dict]:
    """Periksa kandidat duplikat; lempar 422 bila penjelasan kosong, 409 bila perlu peninjauan."""
    if duplicate_ack is not None and not duplicate_ack.explanation.strip():
        raise AppError(
            "VALIDATION_ERROR",
            fields=[
                FieldError(field="duplicate_ack.explanation", message=BLANK_EXPLANATION_MESSAGE)
            ],
        )

    candidates = find_candidates(
        db,
        village_code=village_code,
        nik=nik,
        owner_name=owner_name,
        business_name=business_name,
        exclude_business_id=exclude_business_id,
    )
    if not candidates:
        return []
    if duplicate_ack is None:
        raise AppError("DUPLICATE_REVIEW_REQUIRED", candidates=candidates)

    acked_ids = {str(cid) for cid in duplicate_ack.candidate_ids}
    unacked = [c for c in candidates if c["id"] not in acked_ids]
    if unacked:
        raise AppError("DUPLICATE_REVIEW_REQUIRED", candidates=unacked)
    return [c for c in candidates if c["id"] in acked_ids]


def record_reviews(
    db: Session,
    *,
    business_id: uuid.UUID,
    business_revision: int,
    user_id: uuid.UUID,
    candidates: list[dict],
    explanation: str,
    revision_before: int | None,
) -> None:
    """Simpan keputusan `LANJUT` dan kejadian audit `DUPLICATE_CONTINUED` tanpa menyalin teks."""
    if not candidates:
        return
    for cand in candidates:
        db.add(
            DuplicateReview(
                business_id=business_id,
                candidate_business_id=uuid.UUID(cand["id"]),
                match_reasons=cand["match_reasons"],
                decision="LANJUT",
                explanation=explanation,
                decided_by=user_id,
                business_revision=business_revision,
            )
        )
    record_event(
        db,
        business_id=business_id,
        action="DUPLICATE_CONTINUED",
        actor_kind="PENGGUNA",
        actor_user_id=user_id,
        revision_before=revision_before,
        revision_after=business_revision,
        changes=[],
        reason="DUPLIKAT_DITINJAU",
    )
