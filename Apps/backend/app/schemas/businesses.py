"""Skema keluaran usaha (contracts/api.md §2): BusinessListItem dan BusinessDetail.

Daftar tidak memuat NIK, telepon, atau alamat. Status standardisasi selalu disertai label
"Simulasi — belum distandardisasi" (data-model.md `businesses.standardization_status`, FR-034).
Skema masukan (`BusinessInput`, `StatusChangeInput`) ditambahkan pada T054.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.users import User
from app.settings import STANDARDIZATION

DATA_ORIGIN_LABELS = {
    "ISIAN_FORMULIR": "Isian formulir",
    "DATA_AWAL_SINTETIS": "Data awal sintetis",
}
_STANDARDIZATION_LABELS = {STANDARDIZATION["status"]: STANDARDIZATION["label"]}


class Standardization(BaseModel):
    status: str
    label: str


class ActorRef(BaseModel):
    id: uuid.UUID
    display_name: str


class BusinessListItem(BaseModel):
    id: uuid.UUID
    business_name: str | None
    owner_name: str | None
    business_type_raw: str | None
    district_name: str
    village_name: str
    operational_status: str
    revision: int
    last_verified_at: datetime | None
    standardization: Standardization


class BusinessListOut(BaseModel):
    items: list[BusinessListItem]
    page: int
    page_size: int
    total: int


class BusinessDetail(BaseModel):
    id: uuid.UUID
    district_code: str
    village_code: str
    district_name: str
    village_name: str
    owner_name: str | None
    nik: str | None
    phone: str | None
    address: str | None
    business_name: str | None
    business_type_raw: str | None
    main_product_description: str | None
    years_operating: int | None
    capital_idr: int | None
    annual_sales_band: str | None
    has_nib: bool | None
    nib: str | None
    has_pirt: bool | None
    has_halal: bool | None
    marketing_channels: list[str]
    training_history: list[str]
    operational_status: str
    data_origin: str
    data_origin_label: str
    revision: int
    created_at: datetime
    updated_at: datetime | None
    last_verified_at: datetime | None
    verified_by: ActorRef | None
    standardization: Standardization


def _standardization(business: Business) -> Standardization:
    status = business.standardization_status
    return Standardization(status=status, label=_STANDARDIZATION_LABELS[status])


def list_item(
    business: Business,
    identity: BusinessIdentity | None,
    village_name: str,
    district_name: str,
) -> BusinessListItem:
    return BusinessListItem(
        id=business.id,
        business_name=business.business_name,
        owner_name=identity.owner_name if identity else None,
        business_type_raw=business.business_type_raw,
        district_name=district_name,
        village_name=village_name,
        operational_status=business.operational_status,
        revision=business.revision,
        last_verified_at=business.last_verified_at,
        standardization=_standardization(business),
    )


def detail(
    business: Business,
    identity: BusinessIdentity | None,
    village_name: str,
    district_name: str,
    verifier: User | None,
) -> BusinessDetail:
    return BusinessDetail(
        id=business.id,
        district_code=business.district_code,
        village_code=business.village_code,
        district_name=district_name,
        village_name=village_name,
        owner_name=identity.owner_name if identity else None,
        nik=identity.nik if identity else None,
        phone=identity.phone if identity else None,
        address=identity.address if identity else None,
        business_name=business.business_name,
        business_type_raw=business.business_type_raw,
        main_product_description=business.main_product_description,
        years_operating=business.years_operating,
        capital_idr=business.capital_idr,
        annual_sales_band=business.annual_sales_band,
        has_nib=business.has_nib,
        nib=business.nib,
        has_pirt=business.has_pirt,
        has_halal=business.has_halal,
        marketing_channels=list(business.marketing_channels),
        training_history=list(business.training_history),
        operational_status=business.operational_status,
        data_origin=business.data_origin,
        data_origin_label=DATA_ORIGIN_LABELS[business.data_origin],
        revision=business.revision,
        created_at=business.created_at,
        updated_at=business.updated_at,
        last_verified_at=business.last_verified_at,
        verified_by=(
            ActorRef(id=verifier.id, display_name=verifier.display_name) if verifier else None
        ),
        standardization=_standardization(business),
    )
