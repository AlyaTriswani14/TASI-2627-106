"""Layanan draf formulir server milik operator (FR-030, research R17, KT-19; data-model.md).

- Hanya operator desa yang memiliki desa penugasan.
- Setiap baca/ubah/hapus/konsumsi memeriksa pemilik DAN desa (`owner_user_id` dan `village_code`).
- Isian identitas dipisahkan ke `identity_payload`; isian usaha di `business_payload`.
- Format yang salah menghasilkan `warnings[]` melalui `validation.py` mode `warn`, tanpa menolak
  draf. Penolakan hanya untuk payload > 64 KB, wilayah di luar penugasan, atau `business_id` di luar
  cakupan.
"""

import json
import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth.access import load_business
from app.auth.dependencies import OPERATOR
from app.models.drafts import FormDraft
from app.models.users import User
from app.schemas.businesses import BusinessInput
from app.schemas.errors import AppError, FieldError
from app.services.validation import (
    UNKNOWN_DISTRICT_MESSAGE,
    VILLAGE_NOT_ASSIGNED_MESSAGE,
    VILLAGE_NOT_IN_DISTRICT_MESSAGE,
    check_domain,
    load_context,
    parse_input,
)

MAX_DRAFT_BYTES = 64 * 1024
DEFAULT_LABEL = "Draf tanpa nama"
IDENTITY_FIELDS = frozenset({"owner_name", "nik", "phone", "address"})
_INT_FIELDS = frozenset({"years_operating", "capital_idr"})
_BOOL_FIELDS = frozenset({"has_nib", "has_pirt", "has_halal"})
_LIST_FIELDS = frozenset({"marketing_channels", "training_history"})
_VALIDATABLE_FIELDS = frozenset(BusinessInput.model_fields) - {"draft_id", "duplicate_ack"}


def require_draft_operator(user: User) -> str:
    if user.role != OPERATOR:
        raise AppError("ACCESS_DENIED", reason="peran")
    if user.village_code is None:
        raise AppError("ACCESS_DENIED", reason="operator_tanpa_desa")
    return user.village_code


def draft_label(business_payload: Mapping[str, Any]) -> str:
    raw = business_payload.get("business_name")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return DEFAULT_LABEL


def split_payload(values: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    identity: dict[str, Any] = {}
    business: dict[str, Any] = {}
    for key, value in values.items():
        if key in IDENTITY_FIELDS:
            identity[key] = value
        else:
            business[key] = value
    return business, identity


def merge_payload(draft: FormDraft) -> dict[str, Any]:
    return {**(draft.business_payload or {}), **(draft.identity_payload or {})}


def check_size(values: Mapping[str, Any]) -> None:
    encoded = json.dumps(values, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_DRAFT_BYTES:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="values", message="Ukuran draf melebihi batas 64 KB.")],
        )


def _coerce_for_validation(
    values: Mapping[str, Any], *, default_district: str, default_village: str
) -> dict[str, Any]:
    candidate: dict[str, Any] = {
        "district_code": default_district,
        "village_code": default_village,
    }
    for key, value in values.items():
        if key not in _VALIDATABLE_FIELDS:
            continue
        if key in ("district_code", "village_code"):
            if isinstance(value, str) and value.strip():
                candidate[key] = value
            continue
        if key in _INT_FIELDS:
            if isinstance(value, str):
                stripped = value.strip()
                if stripped == "":
                    candidate[key] = None
                elif stripped.isdigit():
                    candidate[key] = int(stripped)
                else:
                    candidate[key] = value
            else:
                candidate[key] = value
            continue
        if key in _BOOL_FIELDS:
            if value == "":
                candidate[key] = None
            elif value == "ya":
                candidate[key] = True
            elif value == "tidak":
                candidate[key] = False
            else:
                candidate[key] = value
            continue
        if key == "annual_sales_band":
            candidate[key] = None if isinstance(value, str) and not value.strip() else value
            continue
        if key in _LIST_FIELDS:
            candidate[key] = [] if value is None else value
            continue
        candidate[key] = value
    return candidate


def _reject_invalid_region(
    values: Mapping[str, Any],
    *,
    assigned_village: str,
    districts: frozenset[str],
    villages: Mapping[str, str],
) -> None:
    raw_district = values.get("district_code")
    raw_village = values.get("village_code")
    district_str = raw_district.strip() if isinstance(raw_district, str) else ""
    village_str = raw_village.strip() if isinstance(raw_village, str) else ""

    if district_str and district_str not in districts:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="district_code", message=UNKNOWN_DISTRICT_MESSAGE)],
        )
    if village_str and village_str != assigned_village:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="village_code", message=VILLAGE_NOT_ASSIGNED_MESSAGE)],
        )
    if district_str and villages.get(assigned_village) != district_str:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="village_code", message=VILLAGE_NOT_IN_DISTRICT_MESSAGE)],
        )


def compute_warnings(db: Session, user: User, values: Mapping[str, Any]) -> list[FieldError]:
    """Periksa aturan wilayah (ditolak bila salah) lalu kumpulkan peringatan format/domain."""
    village_code = require_draft_operator(user)
    ctx = load_context(db, user)
    _reject_invalid_region(
        values,
        assigned_village=village_code,
        districts=ctx.districts,
        villages=ctx.villages,
    )

    default_district = ctx.villages.get(village_code, "")
    candidate = _coerce_for_validation(
        values, default_district=default_district, default_village=village_code
    )
    parsed, fmt_errors = parse_input(BusinessInput, candidate)
    if parsed is None:
        fallback = dict(candidate)
        for err in fmt_errors:
            if err.field in _LIST_FIELDS:
                fallback[err.field] = []
            elif err.field == "district_code":
                fallback["district_code"] = default_district
            elif err.field == "village_code":
                fallback["village_code"] = village_code
            else:
                fallback[err.field] = None
        parsed, _ = parse_input(BusinessInput, fallback)

    warnings: dict[str, str] = {}
    for err in fmt_errors:
        warnings.setdefault(err.field, err.message)
    if parsed is not None:
        for err in check_domain(parsed, ctx, mode="warn"):
            warnings.setdefault(err.field, err.message)
    return [FieldError(field=field, message=message) for field, message in warnings.items()]


def list_drafts(db: Session, user: User) -> list[FormDraft]:
    village_code = require_draft_operator(user)
    return list(
        db.scalars(
            select(FormDraft)
            .where(FormDraft.owner_user_id == user.id, FormDraft.village_code == village_code)
            .order_by(FormDraft.updated_at.desc(), FormDraft.id.desc())
        )
    )


def load_owned_draft(db: Session, user: User, draft_id: uuid.UUID) -> FormDraft:
    village_code = require_draft_operator(user)
    draft = db.get(FormDraft, draft_id)
    if draft is None:
        raise AppError.not_found(reason="tidak_ada")
    if draft.village_code != village_code:
        raise AppError.not_found(reason="desa_lain")
    if draft.owner_user_id != user.id:
        raise AppError.not_found(reason="bukan_pemilik")
    return draft


def create_draft(
    db: Session,
    user: User,
    *,
    values: Mapping[str, Any],
    business_id: uuid.UUID | None = None,
    base_revision: int | None = None,
) -> tuple[FormDraft, list[FieldError]]:
    village_code = require_draft_operator(user)
    check_size(values)
    if business_id is not None:
        load_business(db, user, business_id, write=True)
    warnings = compute_warnings(db, user, values)
    business_payload, identity_payload = split_payload(values)
    draft = FormDraft(
        owner_user_id=user.id,
        village_code=village_code,
        business_id=business_id,
        base_revision=base_revision,
        business_payload=business_payload,
        identity_payload=identity_payload,
        revision=1,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft, warnings


def update_draft(
    db: Session,
    user: User,
    draft: FormDraft,
    *,
    values: Mapping[str, Any],
    expected_revision: int,
) -> tuple[FormDraft, list[FieldError]]:
    require_draft_operator(user)
    check_size(values)
    warnings = compute_warnings(db, user, values)
    if expected_revision != draft.revision:
        raise AppError("REVISION_CONFLICT")
    business_payload, identity_payload = split_payload(values)
    result = db.execute(
        update(FormDraft)
        .where(
            FormDraft.id == draft.id,
            FormDraft.owner_user_id == user.id,
            FormDraft.revision == expected_revision,
        )
        .values(
            business_payload=business_payload,
            identity_payload=identity_payload,
            revision=FormDraft.revision + 1,
            updated_at=func.now(),
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise AppError("REVISION_CONFLICT")
    db.commit()
    db.refresh(draft)
    return draft, warnings


def delete_draft(db: Session, user: User, draft_id: uuid.UUID) -> None:
    draft = load_owned_draft(db, user, draft_id)
    db.delete(draft)
    db.commit()
