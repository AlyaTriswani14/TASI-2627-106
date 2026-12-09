"""Skema antrean pasangan duplikat staf (contracts 002 §3.3; FR-019, R11; T072).

Teks penjelasan operator (fitur 001) tidak pernah dikirim di sini; hanya ada tanda bahwa operator
menyimpan penjelasan berakses terbatas.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.errors import StrictModel

STAFF_STATUS_LABELS = {
    "BELUM_DITINJAU": "Belum ditinjau",
    "USAHA_SAMA": "Usaha sama",
    "USAHA_BERBEDA": "Usaha berbeda",
    "BELUM_PASTI": "Belum pasti",
}


class BusinessSummary(BaseModel):
    id: uuid.UUID
    owner_name: str | None
    business_name: str | None
    business_type_raw: str | None
    data_origin: str


class PairVillage(BaseModel):
    code: str
    name: str | None
    district_code: str
    district_name: str | None


class DuplicatePairItem(BaseModel):
    id: uuid.UUID
    source: Literal["FORMULIR", "IMPOR"]
    match_reasons: list[str]
    staff_status: str
    staff_status_label: str
    staff_status_version: int
    village: PairVillage
    business: BusinessSummary
    candidate: BusinessSummary
    created_at: datetime


class DuplicatePairPage(BaseModel):
    items: list[DuplicatePairItem]
    page: int
    page_size: int
    total: int


class MarkingOut(BaseModel):
    version: int
    status: str
    status_label: str
    reason: str
    reason_label: str | None
    decided_by: dict[str, str]
    decided_at: datetime


class DuplicatePairDetail(DuplicatePairItem):
    markings: list[MarkingOut]
    decision: str
    decided_at: datetime
    continue_reason: str | None
    continue_reason_label: str | None
    has_operator_explanation: bool


class MarkingInput(StrictModel):
    status: Literal["USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"]
    reason: str = Field(min_length=1, max_length=64)
    expected_version: int = Field(ge=0, le=2_147_483_647)
