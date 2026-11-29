"""GET /api/reference/districts dan /villages (contracts/api.md §3.3; research R13).

Referensi wilayah tidak memuat data pribadi sehingga dapat dibaca semua peran yang masuk; operator
tetap terkunci pada desanya saat menyimpan. Hanya versi wilayah aktif yang dikembalikan.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import current_user
from app.db import get_db
from app.models.users import User
from app.models.wilayah import District, ReferenceVersion, Village
from app.schemas.errors import AppError, FieldError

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


@router.get("/districts")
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


@router.get("/villages")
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
