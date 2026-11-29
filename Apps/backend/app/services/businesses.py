"""Penyimpanan usaha berrevisi (research R9, R14, KT-10, KT-16; FR-021–FR-026).

Setiap penyimpanan terkonfirmasi (tambah, ubah, ubah status) berjalan dalam satu transaksi:
tulis `businesses` dan `business_identity`, naikkan `revision`, simpan satu baris
`business_revisions` dengan snapshot usaha dan identitas terpisah, isi waktu dan pemeriksa
verifikasi, lalu commit sebelum respons dibentuk (KT-32). Konflik revisi memakai
`UPDATE ... WHERE id = ? AND revision = ?`; nol baris berarti `REVISION_CONFLICT`.

Audit (T068), idempotensi (T070), duplikat (T075), dan draf (T084) ditambahkan pada fase berikutnya.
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
from app.services.validation import validate_business

BUSINESS_INPUT_FIELDS = (
    "district_code", "village_code", "business_name", "business_type_raw",
    "main_product_description", "years_operating", "capital_idr", "annual_sales_band", "has_nib",
    "nib", "has_pirt", "has_halal", "marketing_channels", "training_history",
)
IDENTITY_INPUT_FIELDS = ("owner_name", "nik", "phone", "address")
SAME_STATUS_MESSAGE = "Status baru sama dengan status sekarang."


def normalize_name(value: str | None) -> str | None:
    """Huruf kecil dan semua spasi dihapus (research R15, KT-17)."""
    # TODO(T074): pindahkan ke services/duplicates.py bersama normalisasi seed.
    return "".join(value.lower().split()) if value else None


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
    return values


def _identity_values(data: BusinessInput) -> dict:
    values = {name: getattr(data, name) for name in IDENTITY_INPUT_FIELDS}
    values["owner_name_norm"] = normalize_name(data.owner_name)
    return values


def _record_revision(db: Session, business: Business, user: User) -> None:
    db.flush()
    db.refresh(business)
    identity = db.get(BusinessIdentity, business.id)
    db.refresh(identity)
    db.add(
        BusinessRevision(
            business_id=business.id,
            revision=business.revision,
            business_snapshot=snapshot(business),
            identity_snapshot=snapshot(identity),
            created_by=user.id,
        )
    )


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


def create_business(db: Session, user: User, data: BusinessInput) -> Business:
    validate_business(db, user, data)
    now = func.now()
    business = Business(
        **_business_values(data),
        data_origin="ISIAN_FORMULIR",
        operational_status="AKTIF",
        revision=1,
        created_by=user.id,
        last_verified_at=now,
        verified_by=user.id,
    )
    db.add(business)
    db.flush()
    db.add(BusinessIdentity(business_id=business.id, **_identity_values(data)))
    _record_revision(db, business, user)
    db.commit()
    return business


def update_business(
    db: Session, user: User, business: Business, data: BusinessUpdateInput
) -> Business:
    validate_business(db, user, data)
    _bump(db, business, data.revision, user, **_business_values(data))
    db.execute(
        update(BusinessIdentity)
        .where(BusinessIdentity.business_id == business.id)
        .values(**_identity_values(data))
        .execution_options(synchronize_session=False)
    )
    _record_revision(db, business, user)
    db.commit()
    return business


def change_status(
    db: Session, user: User, business: Business, data: StatusChangeInput
) -> Business:
    if data.operational_status == business.operational_status:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="operational_status", message=SAME_STATUS_MESSAGE)],
        )
    _bump(db, business, data.revision, user, operational_status=data.operational_status)
    _record_revision(db, business, user)
    db.commit()
    return business
