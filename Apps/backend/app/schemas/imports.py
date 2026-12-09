"""Skema API impor (contracts 002 §2, §3.1; T042).

Respons `ImportRow` hanya untuk staf dan memuat nilai sumber. Pesan temuan berasal dari katalog
(`services/quality/findings.py`), tidak pernah dari nilai sel.
"""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.models.imports import BatchStatus, RowStatus
from app.schemas.errors import StrictModel
from app.services.quality.capital import MAX_CAPITAL_IDR

# Batas jumlah baris lembar kerja Excel.
MAX_EXCEL_ROW = 1_048_576


class UserRef(BaseModel):
    id: uuid.UUID
    display_name: str


class PreviousBatch(BaseModel):
    id: uuid.UUID
    committed_at: datetime
    committed_by: dict[str, str]
    created_count: int


class SheetOut(BaseModel):
    name: str
    hidden: bool
    row_count: int
    previously_imported: PreviousBatch | None = None


class ImportBatchListItem(BaseModel):
    id: uuid.UUID
    status: BatchStatus
    file_name: str | None
    file_sha256: str
    file_size: int
    sheet_name: str | None
    header_row: int | None
    summary: dict[str, int]
    previous_batch: PreviousBatch | None
    reimport_reason: str | None
    uploaded_by: UserRef
    uploaded_at: datetime
    committed_by: UserRef | None
    committed_at: datetime | None
    created_count: int | None
    capital_rule_version: str | None
    synonyms_version: str | None


class ImportBatchOut(ImportBatchListItem):
    sheets: list[SheetOut]
    mapping: dict[str, str] | None


class BatchEvent(BaseModel):
    action: str
    action_label: str
    actor: dict[str, Any]
    occurred_at: datetime
    counts: dict[str, int]
    reason: str | None
    reason_label: str | None


class ImportBatchDetail(ImportBatchOut):
    events: list[BatchEvent]


class PreviewOut(ImportBatchOut):
    stale_corrections: int
    # Koreksi yang dibatalkan oleh perubahan pemetaan ini (KT-87 revisi; tambahan atas kontrak).
    cancelled_corrections: int


class PreviewState(BaseModel):
    batch: ImportBatchOut
    stale_corrections: int


class BatchPage(BaseModel):
    items: list[ImportBatchListItem]
    page: int
    page_size: int
    total: int


class HeaderInput(StrictModel):
    sheet_name: str = Field(min_length=1, max_length=255)
    header_row: int = Field(ge=1, le=MAX_EXCEL_ROW)


class ColumnOut(BaseModel):
    key: str
    header: str | None
    label: str


class HeaderOut(BaseModel):
    columns: list[ColumnOut]
    suggested_mapping: dict[str, str]
    unmapped_duplicates: list[str]
    reimport: PreviousBatch | None


class ReimportAck(StrictModel):
    reason: Literal["IMPOR_SEBELUMNYA_KELIRU", "DIMINTA_DINAS"]


class PreviewInput(HeaderInput):
    mapping: dict[str, str]
    reimport_ack: ReimportAck | None = None


class FindingOut(BaseModel):
    field: str
    code: str
    severity: Literal["MASALAH", "TEMUAN"]
    message: str


class ImportRowOut(BaseModel):
    row_number: int
    status: RowStatus
    source: dict[str, dict[str, Any]]
    mapped: dict[str, Any]
    findings: list[FindingOut]
    corrections: list[dict[str, Any]]
    duplicate_matches: list[dict[str, Any]]
    duplicate_decision: str | None


class RowPage(BaseModel):
    items: list[ImportRowOut]
    page: int
    page_size: int
    total: int


class ChooseVillage(StrictModel):
    action: Literal["PILIH_DESA"]
    village_code: str = Field(min_length=1, max_length=20)
    apply_to_same_source: bool = False


class FillCapital(StrictModel):
    action: Literal["ISI_MODAL"]
    capital_idr: int = Field(ge=0, le=MAX_CAPITAL_IDR)


class EmptyCapital(StrictModel):
    action: Literal["MODAL_KOSONG"]


class Exclude(StrictModel):
    action: Literal["KECUALIKAN"]


class Include(StrictModel):
    action: Literal["BATAL_KECUALIKAN"]


class DuplicateSeparate(StrictModel):
    action: Literal["DUPLIKAT_IMPOR_TERPISAH"]
    reason: Literal["USAHA_BERBEDA_MENURUT_SUMBER", "PERLU_PENINJAUAN_STAF"]


class DuplicateExclude(StrictModel):
    action: Literal["DUPLIKAT_KECUALIKAN"]


RowAction = Annotated[
    ChooseVillage | FillCapital | EmptyCapital | Exclude | Include | DuplicateSeparate
    | DuplicateExclude,
    Field(discriminator="action"),
]


class RowActionOut(BaseModel):
    rows: list[ImportRowOut]
    summary: dict[str, int]


class ImportSourceOut(BaseModel):
    """Nilai sumber baris impor untuk satu usaha (contracts 002 §3.2; hanya staf)."""

    batch_id: uuid.UUID
    sheet_name: str | None
    row_number: int
    source: dict[str, dict[str, Any]]
    header_columns: list[dict[str, Any]]
    mapping: dict[str, str]
    corrections: list[dict[str, Any]]
    capital_source_text: str | None


class CommitInput(StrictModel):
    """Isi kosong `{}`; kunci idempotensi dikirim lewat header."""
