"""GET /api/reference/districts, /villages, dan /form-options (contracts/api.md §3.3; R11–R13).

Referensi wilayah tidak memuat data pribadi sehingga dapat dibaca semua peran yang masuk; operator
tetap terkunci pada desanya saat menyimpan. Hanya versi wilayah aktif yang dikembalikan.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import OPERATOR, STAFF, current_user, require_roles
from app.db import get_db
from app.models.audit import REASON_LABELS, REASONS_BY_ACTION
from app.models.users import User
from app.models.wilayah import District, ReferenceVersion, Village
from app.schemas.errors import AppError, FieldError, error_responses
from app.services.validation import load_form_options
from app.settings import get_settings

router = APIRouter(prefix="/api/reference")


class VersionOut(BaseModel):
    version_label: str
    source: str
    is_example: bool


class DistrictOut(BaseModel):
    code: str
    name: str


class VillageItemOut(BaseModel):
    code: str
    name: str
    district_code: str


class DistrictsOut(BaseModel):
    version: VersionOut
    items: list[DistrictOut]


class VillagesOut(BaseModel):
    version: VersionOut
    items: list[VillageItemOut]


def _active_version(db: Session) -> ReferenceVersion:
    version = db.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "WILAYAH", ReferenceVersion.is_active.is_(True)
        )
    )
    if version is None:
        raise AppError("SERVICE_UNAVAILABLE")
    return version


def _version_out(version: ReferenceVersion) -> VersionOut:
    return VersionOut(
        version_label=version.version_label, source=version.source, is_example=version.is_example
    )


@router.get("/districts", responses=error_responses(401, 503))
def districts(
    _user: User = Depends(current_user), db: Session = Depends(get_db)
) -> DistrictsOut:
    version = _active_version(db)
    rows = db.scalars(
        select(District).where(District.reference_version_id == version.id).order_by(District.code)
    )
    return DistrictsOut(
        version=_version_out(version),
        items=[DistrictOut(code=d.code, name=d.name) for d in rows],
    )


@router.get("/villages", responses=error_responses(401, 422, 503))
def villages(
    district_code: str, _user: User = Depends(current_user), db: Session = Depends(get_db)
) -> VillagesOut:
    version = _active_version(db)
    district = db.scalar(
        select(District).where(
            District.code == district_code, District.reference_version_id == version.id
        )
    )
    if district is None:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[FieldError(field="district_code", message="Kecamatan tidak dikenal.")],
        )
    rows = db.scalars(
        select(Village)
        .where(Village.district_code == district_code, Village.reference_version_id == version.id)
        .order_by(Village.code)
    )
    return VillagesOut(
        version=_version_out(version),
        items=[
            VillageItemOut(code=v.code, name=v.name, district_code=v.district_code) for v in rows
        ],
    )


class OptionOut(BaseModel):
    code: str
    label: str


class FormOptionsOut(BaseModel):
    status: str
    required_submit_fields: list[str]
    required_status: str
    annual_sales_bands: list[OptionOut]
    marketing_channels: list[OptionOut]
    training_history: list[OptionOut]
    operational_statuses: list[OptionOut]
    change_reasons: list[OptionOut]
    status_change_reasons: list[OptionOut]


OPERATIONAL_STATUS_LABELS = {"AKTIF": "Aktif", "BERHENTI": "Berhenti", "PINDAH": "Pindah"}


def _reasons(action: str) -> list[OptionOut]:
    # Daftar tertutup data-model.md `audit_events.reason`, bukan konfigurasi bebas.
    return [OptionOut(code=c, label=REASON_LABELS[c]) for c in REASONS_BY_ACTION[action]]


form_options_access = require_roles(OPERATOR, STAFF)


@router.get("/form-options", responses=error_responses(401, 403))
def form_options(_user: User = Depends(form_options_access)) -> FormOptionsOut:
    options = load_form_options()
    return FormOptionsOut(
        status=options["status"],
        required_submit_fields=list(get_settings().REQUIRED_SUBMIT_FIELDS),
        required_status="aturan sementara, menunggu keputusan dinas",
        annual_sales_bands=options["annual_sales_bands"],
        marketing_channels=options["marketing_channels"],
        training_history=options["training_history"],
        operational_statuses=[
            OptionOut(code=c, label=label) for c, label in OPERATIONAL_STATUS_LABELS.items()
        ],
        change_reasons=_reasons("BUSINESS_UPDATED"),
        status_change_reasons=_reasons("STATUS_CHANGED"),
    )
