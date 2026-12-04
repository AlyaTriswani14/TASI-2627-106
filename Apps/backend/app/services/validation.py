"""Validasi isian usaha, lapis domain (research R10–R12, KT-11, KT-13; FR-010–FR-015).

Lapis format ada di skema masukan (`schemas/businesses.py`); `parse_input` menjalankannya dan
mengembalikan `fields[]` dengan pemetaan pesan yang sama dengan penangan 422 global. Lapis domain
(`check_domain`) memeriksa atribut wajib dari `REQUIRED_SUBMIT_FIELDS`, pasangan desa–kecamatan
pada referensi wilayah aktif, desa = penugasan operator, NIB bertentangan, dan kode pilihan dari
form-options. Mode `warn` (untuk draf, Fase 6) melewati atribut wajib; aturan lain tetap
dilaporkan. Basis data memasang CHECK/FK sebagai jaring terakhir.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import OPERATOR
from app.models.users import User
from app.models.wilayah import District, ReferenceVersion, Village
from app.schemas.businesses import OPTION_MESSAGE, BusinessInput
from app.schemas.errors import AppError, FieldError, field_errors
from app.settings import get_settings

FORM_OPTIONS_FILE = Path(__file__).resolve().parents[1] / "reference" / "form_options.json"

REQUIRED_MESSAGE = "Isian ini wajib diisi."
UNKNOWN_DISTRICT_MESSAGE = "Kecamatan tidak dikenal pada referensi wilayah."
UNKNOWN_VILLAGE_MESSAGE = "Desa tidak dikenal pada referensi wilayah."
VILLAGE_NOT_IN_DISTRICT_MESSAGE = "Desa tidak termasuk kecamatan yang dipilih."
VILLAGE_NOT_ASSIGNED_MESSAGE = "Desa harus sama dengan desa penugasan Anda."
NIB_CONFLICT_MESSAGE = "Nomor NIB diisi padahal usaha dinyatakan tidak memiliki NIB."

def parse_input[ModelT: BaseModel](
    model: type[ModelT], raw: Mapping[str, Any]
) -> tuple[ModelT | None, list[FieldError]]:
    """Lapis format: model tervalidasi, atau `None` beserta `fields[]`."""
    try:
        return model.model_validate(raw), []
    except ValidationError as exc:
        return None, field_errors(exc.errors())


@lru_cache
def load_form_options() -> dict:
    """Pilihan formulir contoh (KT-14); dibaca sekali dari berkas JSON berversi."""
    return json.loads(FORM_OPTIONS_FILE.read_text(encoding="utf-8"))


def _codes(name: str) -> frozenset[str]:
    return frozenset(item["code"] for item in load_form_options()[name])


@dataclass(frozen=True)
class DomainContext:
    required_fields: tuple[str, ...]
    districts: frozenset[str]
    villages: Mapping[str, str]  # kode desa -> kode kecamatan pada referensi aktif
    assigned_village: str | None  # desa penugasan operator; None = tidak dibatasi
    annual_sales_bands: frozenset[str]
    marketing_channels: frozenset[str]
    training_history: frozenset[str]


def _is_empty(value: Any) -> bool:
    # String kosong/spasi sudah menjadi None di lapis format.
    return value is None or value == []


def check_domain(
    data: BusinessInput, ctx: DomainContext, *, mode: Literal["submit", "warn"] = "submit"
) -> list[FieldError]:
    """Aturan domain; satu pesan per isian, atribut wajib dilaporkan lebih dulu."""
    errors: dict[str, str] = {}

    def add(field: str, message: str) -> None:
        errors.setdefault(field, message)

    if mode == "submit":
        for name in ctx.required_fields:
            if name in BusinessInput.model_fields and _is_empty(getattr(data, name)):
                add(name, REQUIRED_MESSAGE)

    if data.district_code not in ctx.districts:
        add("district_code", UNKNOWN_DISTRICT_MESSAGE)
    village_district = ctx.villages.get(data.village_code)
    if village_district is None:
        add("village_code", UNKNOWN_VILLAGE_MESSAGE)
    elif village_district != data.district_code:
        if "district_code" not in errors:
            add("village_code", VILLAGE_NOT_IN_DISTRICT_MESSAGE)
    elif ctx.assigned_village is not None and data.village_code != ctx.assigned_village:
        add("village_code", VILLAGE_NOT_ASSIGNED_MESSAGE)

    if data.has_nib is False and data.nib is not None:
        add("nib", NIB_CONFLICT_MESSAGE)

    if data.annual_sales_band is not None and data.annual_sales_band not in ctx.annual_sales_bands:
        add("annual_sales_band", OPTION_MESSAGE)
    if any(code not in ctx.marketing_channels for code in data.marketing_channels):
        add("marketing_channels", OPTION_MESSAGE)
    if any(code not in ctx.training_history for code in data.training_history):
        add("training_history", OPTION_MESSAGE)

    return [FieldError(field=field, message=message) for field, message in errors.items()]


def load_context(db: Session, user: User) -> DomainContext:
    """Konteks domain dari referensi wilayah aktif, pengaturan, dan form-options."""
    version_id = select(ReferenceVersion.id).where(
        ReferenceVersion.kind == "WILAYAH", ReferenceVersion.is_active.is_(True)
    )
    districts = frozenset(
        db.scalars(select(District.code).where(District.reference_version_id.in_(version_id)))
    )
    rows = db.execute(
        select(Village.code, Village.district_code).where(
            Village.reference_version_id.in_(version_id)
        )
    )
    villages = {code: district_code for code, district_code in rows}
    return DomainContext(
        required_fields=tuple(get_settings().REQUIRED_SUBMIT_FIELDS),
        districts=districts,
        villages=villages,
        assigned_village=user.village_code if user.role == OPERATOR else None,
        annual_sales_bands=_codes("annual_sales_bands"),
        marketing_channels=_codes("marketing_channels"),
        training_history=_codes("training_history"),
    )


def validate_business(db: Session, user: User, data: BusinessInput) -> None:
    """Mode kirim: tolak dengan 422 `VALIDATION_ERROR` bila ada aturan domain yang dilanggar."""
    errors = check_domain(data, load_context(db, user))
    if errors:
        raise AppError("VALIDATION_ERROR", fields=errors)
