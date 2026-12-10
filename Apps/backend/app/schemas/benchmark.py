"""Skema API benchmark pengembangan (fitur 003 T102; contracts/api.md §3.1–§3.8).

Tidak ada kolom kredensial, URL layanan, atau konteks penyamaran.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError

from app.schemas.errors import FIELD_MESSAGE_TYPE, StrictModel
from app.schemas.imports import UserRef

ConditionType = Literal["B0", "B1", "P1", "P2a", "P2b"]
KValueType = Literal[5, 10, 20]
FusionMethodType = Literal["RRF", "LINEAR"]
RetrievalModeType = Literal["HIBRIDA", "BM25_SAJA"]
AdapterKindType = Literal["SIMULASI", "OPEN_WEIGHT_LOKAL", "PROPRIETARY"]
SimulationScenarioType = Literal[
    "NORMAL",
    "JSON_RUSAK",
    "KODE_LUAR_KAMUS",
    "KODE_LUAR_KANDIDAT",
    "HIERARKI_SALAH",
    "ALASAN_PANJANG",
    "TIMEOUT_SEKALI",
    "TANPA_TOKEN",
    "ABSTAIN",
]
ManifestDirectoryType = Literal["synthetic", "benchmark-local"]
ManifestKindType = Literal["PENGEMBANGAN", "DAFTAR_ID_UJI"]
GlossarySourceType = Literal["AKTIF", "FIXTURE"]
FewshotCountType = Literal[3, 5, 8]


# --- §3.1 Options ---


class KbliOptionOut(BaseModel):
    version_label: str
    pdf_match_status: str


class Bm25IndexOptionOut(BaseModel):
    id: uuid.UUID
    content_sha256: str


class EmbeddingIndexOptionOut(BaseModel):
    id: uuid.UUID
    model_name: str
    is_simulated: bool


class IndexesOptionOut(BaseModel):
    bm25: Bm25IndexOptionOut | None = None
    embedding: EmbeddingIndexOptionOut | None = None


class AdapterOptionOut(BaseModel):
    kind: AdapterKindType
    name: str | None
    status: str


class PromptOptionOut(BaseModel):
    file: str
    sha256: str
    conditions: list[str]


class DinasRuleOptionOut(BaseModel):
    kind: str
    status: str
    version_label: str


class GlossaryFixtureOptionOut(BaseModel):
    file: str
    label: str


class BenchmarkLimitsOut(BaseModel):
    timeout_seconds_max: int = 300
    max_retries_max: int = 5
    repeats_max: int = 3
    samples_max: int = 5


class BenchmarkOptionsOut(BaseModel):
    mode: str
    vector_backend: str | None
    kbli: KbliOptionOut | None
    indexes: IndexesOptionOut
    adapters: list[AdapterOptionOut]
    simulation_scenarios: list[str]
    conditions: list[str]
    k_values: list[int]
    fusion_methods: list[str]
    retrieval_modes: list[str]
    fewshot_counts: list[int]
    prompts: list[PromptOptionOut]
    dinas_rules: list[DinasRuleOptionOut]
    glossary_fixtures: list[GlossaryFixtureOptionOut]
    limits: BenchmarkLimitsOut


# --- §3.2 Manifests ---


class AvailableManifestItemOut(BaseModel):
    directory: ManifestDirectoryType
    filename: str
    registered: bool


class AvailableManifestsOut(BaseModel):
    items: list[AvailableManifestItemOut]


class RegisterManifestInput(StrictModel):
    directory: ManifestDirectoryType
    filename: str = Field(min_length=1, max_length=255)
    kind: ManifestKindType


class DevManifestOut(BaseModel):
    id: uuid.UUID
    kind: str
    filename: str
    directory_key: str
    sha256: str
    record_count: int
    dataset_label: str
    labels_available: bool | None
    warnings: list[str]
    registered_by: UserRef
    registered_at: datetime
    is_active: bool


class DevManifestListOut(BaseModel):
    items: list[DevManifestOut]


# --- §3.3–§3.5 Runs ---


class FusionConfigInput(StrictModel):
    method: FusionMethodType = "RRF"
    rrf_c: int | None = Field(default=60, ge=1, le=1000)
    linear_weight_bm25: float | None = Field(default=None, ge=0.0, le=1.0)
    pool_size: int = Field(default=100, ge=5, le=500)


class AdapterConfigInput(StrictModel):
    kind: AdapterKindType = "SIMULASI"
    simulation_scenario: SimulationScenarioType | None = "NORMAL"


class GlossaryConfigInput(StrictModel):
    source: GlossarySourceType = "AKTIF"
    fixture_file: str | None = None


class BenchmarkRunCreateInput(StrictModel):
    manifest_id: uuid.UUID
    conditions: list[ConditionType] = Field(min_length=1)
    k_values: list[KValueType] = Field(min_length=1)
    fusion: FusionConfigInput = Field(default_factory=FusionConfigInput)
    retrieval_mode: RetrievalModeType = "HIBRIDA"
    adapter: AdapterConfigInput = Field(default_factory=AdapterConfigInput)
    prompt_file: str | None = None
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    repeats: int = Field(default=0, ge=0, le=3)
    consistency_samples: int = Field(default=0, ge=0, le=5)
    sample_temperature: float | None = Field(default=None, gt=0.0, le=2.0)
    fewshot_count: FewshotCountType | None = None
    fewshot_seed: int | None = Field(default=None, ge=0)
    glossary: GlossaryConfigInput = Field(default_factory=GlossaryConfigInput)
    timeout_seconds: int = Field(default=60, ge=1, le=300)
    max_retries: int = Field(default=2, ge=0, le=5)

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> "BenchmarkRunCreateInput":
        self.conditions = list(dict.fromkeys(self.conditions))
        self.k_values = list(dict.fromkeys(self.k_values))
        if self.fusion.pool_size < max(self.k_values):
            raise PydanticCustomError(
                FIELD_MESSAGE_TYPE,
                "Ukuran pool fusi tidak boleh lebih kecil dari nilai k maksimum.",
            )
        if "P2b" in self.conditions and self.fewshot_count is None:
            raise PydanticCustomError(
                FIELD_MESSAGE_TYPE,
                "Jumlah contoh few-shot wajib dipilih untuk kondisi P2b.",
            )
        if self.consistency_samples > 0 and self.sample_temperature is None:
            raise PydanticCustomError(
                FIELD_MESSAGE_TYPE,
                "Temperatur sampel wajib diisi (> 0) bila jumlah sampel konsistensi > 0.",
            )
        if self.glossary.source == "FIXTURE" and not self.glossary.fixture_file:
            raise PydanticCustomError(
                FIELD_MESSAGE_TYPE,
                "Berkas glosarium fixture wajib dipilih.",
            )
        return self


class RunProgressOut(BaseModel):
    done: int
    total: int


class RunManifestRefOut(BaseModel):
    id: uuid.UUID
    filename: str
    sha256: str
    dataset_label: str


class RejectionReasonOut(BaseModel):
    code: str
    message: str


class BenchmarkRunListItemOut(BaseModel):
    id: uuid.UUID
    status: str
    mode: str
    conditions: list[str]
    k_values: list[int]
    fusion: dict[str, Any]
    adapter: dict[str, Any]
    is_simulated: bool
    simulation_label: str | None
    progress: RunProgressOut
    created_by: UserRef
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class BenchmarkRunListOut(BaseModel):
    items: list[BenchmarkRunListItemOut]
    page: int
    page_size: int
    total: int


class BenchmarkRunDetailOut(BaseModel):
    id: uuid.UUID
    status: str
    mode: str
    config: dict[str, Any]
    config_sha256: str
    manifest: RunManifestRefOut
    is_simulated: bool
    simulation_label: str | None
    rejection_reasons: list[RejectionReasonOut]
    error_summary: str | None
    progress: RunProgressOut
    summary: dict[str, Any] | None
    created_by: UserRef
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


# --- §3.6–§3.8 Records, Calls, Export ---


class BenchmarkRecordItemOut(BaseModel):
    id: uuid.UUID
    config_key: str
    record_id: str
    payload: dict[str, Any]
    masking_counts: dict[str, int]
    retrieval_status: str
    candidates: list[dict[str, Any]]
    raw_output: str | None
    raw_output_masking_counts: dict[str, int]
    violations: list[str]
    predicted_class: str | None
    predicted_major_group: str | None
    output_status: str | None
    is_abstain: bool
    label_major_group: str | None
    label_class: str | None
    exclusion_reason: str | None
    created_at: datetime


class BenchmarkRecordPageOut(BaseModel):
    items: list[BenchmarkRecordItemOut]
    page: int
    page_size: int
    total: int


class ModelCallItemOut(BaseModel):
    id: uuid.UUID
    record_id: str | None
    config_key: str | None
    call_kind: str
    attempt: int
    sample_index: int | None
    adapter_kind: str
    adapter_name: str
    model_version: str
    params: dict[str, Any]
    status: str
    duration_ms: int
    tokens_in: int | None
    tokens_out: int | None
    token_null_reason: str | None
    cost: Decimal | None
    cost_currency: str | None
    tariff_ref: str | None
    cost_null_reason: str | None
    cache_used: bool
    created_at: datetime


class ModelCallPageOut(BaseModel):
    items: list[ModelCallItemOut]
    page: int
    page_size: int
    total: int


class BenchmarkExportOut(BaseModel):
    label: str | None
    run: BenchmarkRunDetailOut
    summary: dict[str, Any] | None
    records: list[BenchmarkRecordItemOut]
    calls: list[ModelCallItemOut]
    run_manifest: dict[str, Any]
