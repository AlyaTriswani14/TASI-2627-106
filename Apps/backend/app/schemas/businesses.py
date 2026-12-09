"""Skema usaha (contracts/api.md §2).

Keluaran: daftar tidak memuat NIK, telepon, atau alamat. Status standardisasi selalu disertai label
"Simulasi — belum distandardisasi" (data-model.md `businesses.standardization_status`, FR-034).

Masukan (lapis format, research R10, KT-11/KT-12): bilangan bulat ketat (string, pecahan, boolean
ditolak), pola NIK/NIB/telepon, batas panjang tanpa pemotongan, atribut tak dikenal ditolak. Setiap
isian yang gagal mendapat satu pesan khusus isian berbahasa Indonesia yang tidak menyalin nilai.
Atribut wajib, wilayah, NIB bertentangan, dan kode pilihan diperiksa di `services/validation.py`.
"""

import uuid
from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.models.audit import REASONS_BY_ACTION
from app.models.businesses import OPERATIONAL_STATUSES, Business
from app.models.identity import BusinessIdentity
from app.models.users import User
from app.schemas.errors import FIELD_MESSAGE_TYPE, StrictModel
from app.schemas.scale import ScaleResult
from app.settings import STANDARDIZATION

# Kode tertutup diambil dari definisi tunggal model (KT-36), tidak disalin.
OperationalStatus = Literal[OPERATIONAL_STATUSES]  # type: ignore[valid-type]
ChangeReason = Literal[REASONS_BY_ACTION["BUSINESS_UPDATED"]]  # type: ignore[valid-type]
StatusReason = Literal[REASONS_BY_ACTION["STATUS_CHANGED"]]  # type: ignore[valid-type]

# Batas atas angka: modal sampai bilangan bulat aman JavaScript (frontend memakai Number);
# lama usaha dan revisi sampai INTEGER PostgreSQL.
MAX_CAPITAL_IDR = 9_007_199_254_740_991
MAX_INT32 = 2_147_483_647

TEXT_LIMITS = {
    "owner_name": 150,
    "business_name": 150,
    "business_type_raw": 200,
    "address": 500,
    "main_product_description": 1000,
}
TEXT_LABELS = {
    "owner_name": "Nama pengusaha",
    "business_name": "Nama usaha",
    "business_type_raw": "Jenis usaha",
    "address": "Alamat",
    "main_product_description": "Deskripsi produk utama",
}
OPTION_MESSAGE = "Pilih dari daftar yang tersedia."
BUSINESS_FIELD_MESSAGES = {
    "district_code": "Pilih kecamatan dari daftar.",
    "village_code": "Pilih desa dari daftar.",
    "nik": "NIK harus tepat 16 digit angka tanpa spasi.",
    "nib": "NIB harus tepat 13 digit angka.",
    "phone": (
        "Nomor telepon hanya berisi angka dengan tanda + opsional di awal, maksimal 20 karakter."
    ),
    "capital_idr": "Modal harus bilangan bulat rupiah penuh tanpa tanda minus, mis. 2500000.",
    "years_operating": "Lama usaha harus bilangan bulat tahun, 0 atau lebih.",
    "annual_sales_band": OPTION_MESSAGE,
    "marketing_channels": OPTION_MESSAGE,
    "training_history": OPTION_MESSAGE,
    "has_nib": "Pilih ya atau tidak.",
    "has_pirt": "Pilih ya atau tidak.",
    "has_halal": "Pilih ya atau tidak.",
    "draft_id": "Format pengenal draf tidak sesuai.",
    "duplicate_ack": "Penjelasan kemungkinan duplikat tidak sesuai (maksimal 500 karakter).",
    **{
        name: f"{TEXT_LABELS[name]} harus berupa teks, maksimal {limit:,} karakter.".replace(
            ",", "."
        )
        for name, limit in TEXT_LIMITS.items()
    },
}
# Isian opsional berbentuk teks: string kosong atau hanya spasi berarti "tidak diisi" (null),
# sehingga atribut wajib yang hanya berisi spasi tetap tertangkap sebagai kosong. Nilai lain tidak
# dipangkas: NIK/NIB/telepon berspasi ditolak, bukan dibersihkan diam-diam.
BLANK_TO_NULL = frozenset({"owner_name", "nik", "phone", "address", "nib", *TEXT_LIMITS})


def _text(limit: int) -> Any:
    return Annotated[StrictStr, Field(max_length=limit)] | None


class FieldMessageModel(StrictModel):
    """Model masukan yang mengganti galat Pydantic dengan pesan khusus isian."""

    FIELD_MESSAGES: ClassVar[dict[str, str]] = {}
    MISSING_MESSAGES: ClassVar[dict[str, str]] = {}

    @model_validator(mode="wrap")
    @classmethod
    def _missing_field_message(cls, value: Any, handler: Any) -> Any:
        try:
            return handler(value)
        except ValidationError as exc:
            if not cls.MISSING_MESSAGES:
                raise
            # KT-48: terjemahkan field wajib yang tidak dikirim ke pesan khusus isian.
            updated = []
            changed = False
            for err in exc.errors():
                loc = err.get("loc", ())
                field = str(loc[0]) if loc else ""
                if err.get("type") == "missing" and field in cls.MISSING_MESSAGES:
                    changed = True
                    updated.append(
                        {
                            "type": PydanticCustomError(
                                FIELD_MESSAGE_TYPE, cls.MISSING_MESSAGES[field]
                            ),
                            "loc": loc,
                            "input": err.get("input"),
                        }
                    )
                else:
                    updated.append(
                        {
                            "type": err["type"],
                            "loc": loc,
                            "msg": err["msg"],
                            "input": err.get("input"),
                        }
                    )
            if not changed:
                raise
            raise ValidationError.from_exception_data(cls.__name__, updated) from None

    @field_validator("*", mode="wrap")
    @classmethod
    def _field_message(
        cls, value: Any, handler: ValidatorFunctionWrapHandler, info: ValidationInfo
    ) -> Any:
        if info.field_name in BLANK_TO_NULL and isinstance(value, str) and not value.strip():
            return None
        try:
            return handler(value)
        except ValidationError:
            message = cls.FIELD_MESSAGES.get(info.field_name or "")
            if message is None:
                raise
            raise PydanticCustomError(FIELD_MESSAGE_TYPE, message) from None


class DuplicateAck(StrictModel):
    """Keputusan "lanjut" atas peringatan duplikat; diproses pada T075 (Fase 4)."""

    candidate_ids: list[uuid.UUID]
    explanation: Annotated[StrictStr, Field(max_length=500)]


class BusinessInput(FieldMessageModel):
    """Isi `POST /api/businesses` (contracts/api.md §2, data-model.md)."""

    FIELD_MESSAGES: ClassVar[dict[str, str]] = BUSINESS_FIELD_MESSAGES

    district_code: StrictStr
    village_code: StrictStr
    owner_name: _text(150) = None
    nik: Annotated[StrictStr, Field(pattern=r"^[0-9]{16}$")] | None = None
    phone: Annotated[StrictStr, Field(pattern=r"^\+?[0-9]+$", max_length=20)] | None = None
    address: _text(500) = None
    business_name: _text(150) = None
    business_type_raw: _text(200) = None
    main_product_description: _text(1000) = None
    years_operating: Annotated[StrictInt, Field(ge=0, le=MAX_INT32)] | None = None
    capital_idr: Annotated[StrictInt, Field(ge=0, le=MAX_CAPITAL_IDR)] | None = None
    annual_sales_band: StrictStr | None = None
    has_nib: StrictBool | None = None
    nib: Annotated[StrictStr, Field(pattern=r"^[0-9]{13}$")] | None = None
    has_pirt: StrictBool | None = None
    has_halal: StrictBool | None = None
    marketing_channels: list[StrictStr] = Field(default_factory=list)
    training_history: list[StrictStr] = Field(default_factory=list)
    # Diterima sesuai kontrak; penanganannya pada T084 (draf) dan T075 (duplikat).
    draft_id: uuid.UUID | None = None
    duplicate_ack: DuplicateAck | None = None


class BusinessUpdateInput(BusinessInput):
    """Isi `PUT /api/businesses/{id}`: BusinessInput + revisi dan alasan perubahan opsional."""

    FIELD_MESSAGES: ClassVar[dict[str, str]] = {
        **BUSINESS_FIELD_MESSAGES,
        "revision": "Nomor revisi tidak sesuai. Muat ulang halaman lalu coba lagi.",
        "change_reason": "Alasan perubahan harus dipilih dari daftar, atau dikosongkan.",
    }
    MISSING_MESSAGES: ClassVar[dict[str, str]] = {
        "revision": "Nomor revisi tidak sesuai. Muat ulang halaman lalu coba lagi.",
    }

    revision: Annotated[StrictInt, Field(ge=1, le=MAX_INT32)]
    change_reason: ChangeReason | None = None


class StatusChangeInput(FieldMessageModel):
    """Isi `POST /api/businesses/{id}/status`; alasan wajib dari daftar tertutup (FR-025)."""

    FIELD_MESSAGES: ClassVar[dict[str, str]] = {
        "operational_status": "Pilih status operasional dari daftar.",
        "reason": "Pilih alasan perubahan status dari daftar.",
        "revision": "Nomor revisi tidak sesuai. Muat ulang halaman lalu coba lagi.",
    }
    MISSING_MESSAGES: ClassVar[dict[str, str]] = FIELD_MESSAGES

    operational_status: OperationalStatus
    reason: StatusReason
    revision: Annotated[StrictInt, Field(ge=1, le=MAX_INT32)]

DATA_ORIGIN_LABELS = {
    "ISIAN_FORMULIR": "Isian formulir",
    "DATA_AWAL_SINTETIS": "Data awal sintetis",
    "IMPOR": "Impor",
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
    # Fitur 002 (contracts 002 §3.2).
    data_origin: str
    data_origin_label: str
    import_incomplete: bool
    # Skala per kriteria (contracts 002 §2); null hanya sebelum `recompute_scale` pertama.
    scale: ScaleResult | None = None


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
    # Fitur 002 (contracts 002 §2): asal modal, teks sumber modal (hanya staf; null untuk
    # operator), dan asal impor sesuai peran (null bila bukan hasil impor).
    capital_origin: str | None = None
    capital_source_text: str | None = None
    scale: ScaleResult | None = None
    import_: "ImportProvenanceStaff | ImportProvenance | None" = Field(
        default=None, alias="import"
    )

    model_config = ConfigDict(populate_by_name=True)


class ProvenanceFinding(BaseModel):
    field: str
    code: str
    message: str


class ImportProvenance(BaseModel):
    """Bagian asal impor yang boleh dibaca operator desa."""

    imported_at: datetime
    row_number: int
    incomplete: bool
    findings: list[ProvenanceFinding]


class ImportProvenanceStaff(ImportProvenance):
    """Rincian batch tambahan untuk staf dinas."""

    batch_id: uuid.UUID
    sheet_name: str | None
    file_name: str | None
    imported_by: ActorRef | None


BusinessDetail.model_rebuild()


def _standardization(business: Business) -> Standardization:
    status = business.standardization_status
    return Standardization(status=status, label=_STANDARDIZATION_LABELS[status])


def list_item(
    business: Business,
    identity: BusinessIdentity | None,
    village_name: str,
    district_name: str,
    *,
    scale: ScaleResult | None = None,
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
        data_origin=business.data_origin,
        data_origin_label=DATA_ORIGIN_LABELS[business.data_origin],
        import_incomplete=business.import_incomplete,
        scale=scale,
    )


def detail(
    business: Business,
    identity: BusinessIdentity | None,
    village_name: str,
    district_name: str,
    verifier: User | None,
    *,
    provenance: "ImportProvenance | None" = None,
    capital_source_text: str | None = None,
    scale: ScaleResult | None = None,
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
        capital_origin=business.capital_origin,
        capital_source_text=capital_source_text,
        scale=scale,
        import_=provenance,
    )


class AuditActor(BaseModel):
    kind: str
    id: uuid.UUID | None
    display_name: str


class AuditValueChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    field_label: str
    old: Any = None
    new: Any = None


class AuditIdentityChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    field_label: str
    identity: Literal[True]


class AuditRedactedChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    field_label: str
    redacted: Literal[True]


AuditChange = AuditIdentityChange | AuditRedactedChange | AuditValueChange


class AuditEventItem(BaseModel):
    id: int
    action: str
    action_label: str
    actor: AuditActor
    occurred_at: datetime
    revision_before: int | None
    revision_after: int
    changes: list[AuditChange]
    reason: str | None
    reason_label: str | None


class AuditEventListOut(BaseModel):
    items: list[AuditEventItem]


class DuplicateCandidate(BaseModel):
    id: uuid.UUID
    business_name: str | None
    owner_name: str | None
    business_type_raw: str | None
    match_reasons: list[str]


class DuplicateCheckListOut(BaseModel):
    items: list[DuplicateCandidate]
