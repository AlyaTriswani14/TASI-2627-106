"""Penyimpanan usaha berrevisi (research R9, R14, KT-10, KT-16; FR-021–FR-026).

Setiap penyimpanan terkonfirmasi (tambah, ubah, ubah status) berjalan dalam satu transaksi:
tulis `businesses` dan `business_identity`, naikkan `revision`, simpan satu baris
`business_revisions` dengan snapshot usaha dan identitas terpisah, isi waktu dan pemeriksa
verifikasi, lalu commit sebelum respons dibentuk (KT-32). Konflik revisi memakai
`UPDATE ... WHERE id = ? AND revision = ?`; nol baris berarti `REVISION_CONFLICT`.

Audit (T068), idempotensi (T070), duplikat (T075), dan draf (T084) ditambahkan pada fase berikutnya.

Fitur 002 (T024, R10, R15): penyimpanan formulir mengisi `business_type_key` dan `owner_name_key`
(`identity_key`), `capital_origin = 'ISIAN'` bila modal diisi/berubah lewat formulir, dan
`import_incomplete = false` pada PUT. Aturan duplikat formulir dan kolom `*_norm` tidak berubah.
Skala per kriteria (T088, R14) dihitung dari aturan `SKALA_USAHA` aktif pada setiap tambah/ubah
sebelum revisi dicatat, sehingga snapshot revisi memuat skala saat itu. Ubah status tidak
menghitung ulang karena modal dan kisaran tidak berubah.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.revisions import BusinessRevision
from app.models.users import User
from app.schemas.businesses import BusinessInput, BusinessUpdateInput, StatusChangeInput
from app.schemas.errors import AppError, FieldError
from app.services.audit import build_changes, record_event
from app.services.drafts import load_owned_draft
from app.services.duplicates import normalize_name, record_reviews, review_or_raise
from app.services.quality.identity_keys import identity_key
from app.services.quality.rules import load_active_rule
from app.services.quality.scale import scale_columns
from app.services.validation import validate_business

BUSINESS_INPUT_FIELDS = (
    "district_code", "village_code", "business_name", "business_type_raw",
    "main_product_description", "years_operating", "capital_idr", "annual_sales_band", "has_nib",
    "nib", "has_pirt", "has_halal", "marketing_channels", "training_history",
)
IDENTITY_INPUT_FIELDS = ("owner_name", "nik", "phone", "address")
SAME_STATUS_MESSAGE = "Status baru sama dengan status sekarang."


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def snapshot(obj: Any) -> dict:
    """Seluruh kolom tabel objek ORM sebagai JSON (snapshot revisi)."""
    return {c.key: _jsonable(getattr(obj, c.key)) for c in obj.__table__.columns}


def _business_values(data: BusinessInput) -> dict:
    values = {name: getattr(data, name) for name in BUSINESS_INPUT_FIELDS}
    values["business_name_norm"] = normalize_name(data.business_name)
    values["business_type_key"] = identity_key(data.business_type_raw)
    return values


def _scale_values(db: Session, data: BusinessInput) -> dict:
    """Skala per kriteria dari aturan aktif, dihitung ulang pada setiap simpan (FR-027, R14)."""
    rule = load_active_rule(db, "SKALA_USAHA")
    return scale_columns(data.capital_idr, data.annual_sales_band, rule, computed_at=func.now())


def _identity_values(data: BusinessInput) -> dict:
    values = {name: getattr(data, name) for name in IDENTITY_INPUT_FIELDS}
    values["owner_name_norm"] = normalize_name(data.owner_name)
    values["owner_name_key"] = identity_key(data.owner_name)
    return values


def _combined_snapshot(business: Business, identity: BusinessIdentity | None) -> dict:
    combined = snapshot(business)
    if identity is not None:
        combined.update(snapshot(identity))
    return combined


def _record_revision(db: Session, business: Business, user: User) -> BusinessIdentity | None:
    db.flush()
    db.refresh(business)
    identity = db.get(BusinessIdentity, business.id)
    if identity is not None:
        db.refresh(identity)
    db.add(
        BusinessRevision(
            business_id=business.id,
            revision=business.revision,
            business_snapshot=snapshot(business),
            identity_snapshot=snapshot(identity) if identity is not None else {},
            created_by=user.id,
        )
    )
    return identity


def _conflict() -> AppError:
    return AppError("REVISION_CONFLICT")


def _bump(db: Session, business: Business, expected_revision: int, user: User, **values) -> None:
    """Naikkan revisi bila revisi di basis data masih `expected_revision`, atau 409."""
    if expected_revision != business.revision:
        raise _conflict()
    now = func.now()
    result = db.execute(
        update(Business)
        .where(Business.id == business.id, Business.revision == expected_revision)
        .values(
            **values,
            revision=Business.revision + 1,
            updated_at=now,
            updated_by=user.id,
            last_verified_at=now,
            verified_by=user.id,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise _conflict()


def create_business(
    db: Session, user: User, data: BusinessInput, *, commit: bool = True
) -> Business:
    draft = load_owned_draft(db, user, data.draft_id) if data.draft_id is not None else None
    validate_business(db, user, data)
    acked_candidates = review_or_raise(
        db,
        village_code=data.village_code,
        nik=data.nik,
        owner_name=data.owner_name,
        business_name=data.business_name,
        duplicate_ack=data.duplicate_ack,
    )
    now = func.now()
    business = Business(
        **_business_values(data),
        **_scale_values(db, data),
        data_origin="ISIAN_FORMULIR",
        capital_origin="ISIAN" if data.capital_idr is not None else None,
        operational_status="AKTIF",
        revision=1,
        created_by=user.id,
        last_verified_at=now,
        verified_by=user.id,
    )
    db.add(business)
    db.flush()
    db.add(BusinessIdentity(business_id=business.id, **_identity_values(data)))
    identity = _record_revision(db, business, user)
    record_event(
        db,
        business_id=business.id,
        action="BUSINESS_CREATED",
        actor_kind="PENGGUNA",
        actor_user_id=user.id,
        revision_before=None,
        revision_after=business.revision,
        changes=build_changes(None, _combined_snapshot(business, identity)),
        reason="PENDATAAN_BARU",
    )
    if acked_candidates and data.duplicate_ack is not None:
        record_reviews(
            db,
            business_id=business.id,
            business_revision=business.revision,
            user_id=user.id,
            candidates=acked_candidates,
            explanation=data.duplicate_ack.explanation,
            revision_before=None,
        )
    if draft is not None:
        db.delete(draft)
    if commit:
        db.commit()
    return business


def update_business(
    db: Session, user: User, business: Business, data: BusinessUpdateInput, *, commit: bool = True
) -> Business:
    draft = load_owned_draft(db, user, data.draft_id) if data.draft_id is not None else None
    if draft is not None and draft.business_id is not None and draft.business_id != business.id:
        raise AppError.not_found(reason="draf_usaha_lain")
    validate_business(db, user, data)
    if data.revision != business.revision:
        raise _conflict()
    before_revision = business.revision
    before_identity = db.get(BusinessIdentity, business.id)
    before = _combined_snapshot(business, before_identity)
    old_nik = before_identity.nik if before_identity else None
    old_owner = before_identity.owner_name if before_identity else None
    acked_candidates: list[dict] = []
    if (
        data.nik != old_nik
        or data.owner_name != old_owner
        or data.business_name != business.business_name
    ):
        acked_candidates = review_or_raise(
            db,
            village_code=data.village_code,
            nik=data.nik,
            owner_name=data.owner_name,
            business_name=data.business_name,
            duplicate_ack=data.duplicate_ack,
            exclude_business_id=business.id,
        )
    elif data.duplicate_ack is not None and not data.duplicate_ack.explanation.strip():
        review_or_raise(
            db,
            village_code=data.village_code,
            nik=None,
            owner_name=None,
            business_name=None,
            duplicate_ack=data.duplicate_ack,
        )

    values = _business_values(data)
    values.update(_scale_values(db, data))
    # Simpan formulir oleh operator: validasi penuh fitur 001 sudah berlaku (FR-013 fitur 002).
    values["import_incomplete"] = False
    if data.capital_idr != business.capital_idr:
        values["capital_origin"] = "ISIAN"
    _bump(db, business, data.revision, user, **values)
    db.execute(
        update(BusinessIdentity)
        .where(BusinessIdentity.business_id == business.id)
        .values(**_identity_values(data))
        .execution_options(synchronize_session=False)
    )
    identity = _record_revision(db, business, user)
    record_event(
        db,
        business_id=business.id,
        action="BUSINESS_UPDATED",
        actor_kind="PENGGUNA",
        actor_user_id=user.id,
        revision_before=before_revision,
        revision_after=business.revision,
        changes=build_changes(before, _combined_snapshot(business, identity)),
        reason=data.change_reason,
    )
    if acked_candidates and data.duplicate_ack is not None:
        record_reviews(
            db,
            business_id=business.id,
            business_revision=business.revision,
            user_id=user.id,
            candidates=acked_candidates,
            explanation=data.duplicate_ack.explanation,
            revision_before=before_revision,
        )
    if draft is not None:
        db.delete(draft)
    if commit:
        db.commit()
    return business


def change_status(
    db: Session, user: User, business: Business, data: StatusChangeInput, *, commit: bool = True
) -> Business:
    if data.operational_status == business.operational_status:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="operational_status", message=SAME_STATUS_MESSAGE)],
        )
    before_revision = business.revision
    old_status = business.operational_status
    _bump(db, business, data.revision, user, operational_status=data.operational_status)
    _record_revision(db, business, user)
    record_event(
        db,
        business_id=business.id,
        action="STATUS_CHANGED",
        actor_kind="PENGGUNA",
        actor_user_id=user.id,
        revision_before=before_revision,
        revision_after=business.revision,
        changes=build_changes(
            {"operational_status": old_status},
            {"operational_status": business.operational_status},
        ),
        reason=data.reason,
    )
    if commit:
        db.commit()
    return business
