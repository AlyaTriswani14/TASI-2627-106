"""Amplop kesalahan JSON dan kode kesalahan (contracts/api.md §1, research R7)."""

from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """Model dasar masukan: atribut tak dikenal ditolak."""

    model_config = ConfigDict(extra="forbid")


# kode -> (status HTTP bawaan, pesan dasar Bahasa Indonesia)
ERROR_CODES: dict[str, tuple[int, str]] = {
    "VALIDATION_ERROR": (422, "Periksa kembali isian yang ditandai."),
    "ACCESS_DENIED": (403, "Peran Anda tidak memiliki akses ke halaman atau tindakan ini."),
    "REVISION_CONFLICT": (
        409,
        "Data ini sudah diubah oleh sesi lain. Muat ulang untuk melihat perubahan terbaru.",
    ),
    "SERVICE_UNAVAILABLE": (
        503,
        "Layanan tidak tersedia. Isian Anda belum tersimpan; coba lagi beberapa saat.",
    ),
    "UNAUTHENTICATED": (401, "Sesi Anda berakhir. Silakan masuk kembali."),
    "LOGIN_FAILED": (401, "Nama pengguna atau kata sandi salah."),
    "DUPLICATE_REVIEW_REQUIRED": (
        409,
        "Ada usaha di desa ini dengan NIK atau nama yang sama. Periksa sebelum melanjutkan.",
    ),
    "IDEMPOTENCY_KEY_REUSED": (
        422,
        "Permintaan tidak dapat diproses. Muat ulang halaman lalu coba lagi.",
    ),
    # Fitur 002 (contracts 002 §1). Pesan tidak pernah memuat nama berkas, sheet, header, atau
    # nilai sel.
    "FILE_REJECTED": (422, "Berkas tidak dapat diimpor."),
    "FILE_TOO_LARGE": (413, "Ukuran berkas melebihi 10 MB."),
    "REIMPORT_CONFIRMATION_REQUIRED": (409, "Berkas dan sheet ini sudah pernah diimpor."),
    "ROWS_UNRESOLVED": (
        409,
        "Masih ada baris bermasalah. Perbaiki atau kecualikan sebelum konfirmasi.",
    ),
    "BATCH_STATE_CONFLICT": (409, "Status impor sudah berubah. Muat ulang halaman."),
    # Fitur 003 (contracts 003 §1). `MANIFEST_REJECTED` membawa `violations[]` lewat `extra`;
    # pesan tidak pernah memuat teks record, konteks nama, atau kredensial.
    "KBLI_NOT_FOUND": (404, "Kode tidak ditemukan pada KBLI 2025."),
    "KBLI_NOT_LOADED": (503, "Kamus KBLI 2025 belum dimuat."),
    "MANIFEST_REJECTED": (422, "Manifest tidak dapat didaftarkan."),
    "RUN_NOT_FOUND": (404, "Run tidak ditemukan."),
}

# Pesan tambahan per alasan penolakan berkas (`FILE_REJECTED.reason`).
FILE_REJECTED_MESSAGES = {
    "BUKAN_XLSX": "Berkas bukan berkas Excel .xlsx.",
    "RUSAK": "Berkas rusak atau tidak lengkap.",
    "TERLINDUNGI_ATAU_XLS": (
        "Berkas terlindungi kata sandi atau berformat .xls lama. Simpan ulang sebagai .xlsx tanpa "
        "kata sandi."
    ),
    "TIDAK_AMAN": "Struktur berkas tidak aman untuk dibaca.",
    "TANPA_DATA": "Tidak ada sheet yang berisi data.",
    "TERLALU_BANYAK_BARIS": (
        "Sheet berisi lebih dari 5.000 baris. Pecah berkas menjadi beberapa bagian."
    ),
}

# ACCESS_DENIED karena objek tidak ada atau di luar cakupan desa: respons identik (404).
NOT_FOUND_MESSAGE = "Data tidak ditemukan atau Anda tidak berhak mengaksesnya."


class FieldError(BaseModel):
    field: str
    message: str


# Pesan per jenis galat Pydantic. Pesan tidak pernah menyalin nilai isian.
VALIDATION_MESSAGES = {
    "missing": "Isian ini wajib diisi.",
    "extra_forbidden": "Isian ini tidak dikenal.",
    "int_type": "Harus bilangan bulat.",
    "int_parsing": "Harus bilangan bulat.",
    "int_from_float": "Harus bilangan bulat.",
    "bool_type": "Harus ya atau tidak.",
    "bool_parsing": "Harus ya atau tidak.",
    "string_type": "Harus berupa teks.",
    "string_pattern_mismatch": "Format tidak sesuai.",
    "string_too_long": "Teks melebihi batas panjang.",
    "greater_than_equal": "Tidak boleh bernilai negatif.",
    "list_type": "Harus berupa daftar pilihan.",
    "uuid_parsing": "Format pengenal tidak sesuai.",
    "uuid_type": "Format pengenal tidak sesuai.",
    "json_invalid": "Isi permintaan bukan JSON yang sah.",
    "literal_error": "Pilihan tidak dikenal.",
    "enum": "Pilihan tidak dikenal.",
}
# Galat ber-pesan khusus isian dari skema masukan (lihat `schemas/businesses.py`). Pesannya
# ditulis aplikasi, bukan disalin dari nilai isian.
FIELD_MESSAGE_TYPE = "pesan_isian"
_LOC_PREFIXES = {"body", "query", "path", "header", "cookie"}


def field_errors(errors: Iterable[Mapping[str, Any]]) -> list[FieldError]:
    """Ubah daftar galat Pydantic menjadi `fields[]` (satu pesan per isian, tanpa nilai isian)."""
    result: list[FieldError] = []
    seen: set[str] = set()
    for err in errors:
        loc = [str(part) for part in err.get("loc", ())]
        if loc and loc[0] in _LOC_PREFIXES:
            loc = loc[1:]
        field = ".".join(loc) or "body"
        if field in seen:
            continue
        seen.add(field)
        if err.get("type") == FIELD_MESSAGE_TYPE:
            message = str(err.get("msg"))
        else:
            message = VALIDATION_MESSAGES.get(err.get("type", ""), "Isian tidak valid.")
        result.append(FieldError(field=field, message=message))
    return result


class AppError(Exception):
    """Kesalahan aplikasi yang diterjemahkan menjadi amplop JSON."""

    def __init__(
        self,
        code: str,
        *,
        status: int | None = None,
        message: str | None = None,
        fields: list[FieldError] | None = None,
        candidates: list[dict] | None = None,
        reason: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        default_status, default_message = ERROR_CODES[code]
        self.code = code
        self.status = status or default_status
        self.message = message or default_message
        self.fields = fields
        self.candidates = candidates
        # Alasan penolakan untuk log operasional saja; tidak pernah masuk respons (FR-029a).
        self.reason = reason
        # Atribut tambahan amplop (fitur 002): `reason` berkas, `row_numbers`, `total`,
        # `previous_batch`. Tidak pernah memuat nilai sel atau nama berkas.
        self.extra = extra or {}
        super().__init__(code)

    @classmethod
    def not_found(cls, reason: str | None = None) -> "AppError":
        return cls("ACCESS_DENIED", status=404, message=NOT_FOUND_MESSAGE, reason=reason)

    def body(self) -> dict:
        error: dict = {"code": self.code, "message": self.message}
        if self.fields is not None:
            error["fields"] = [f.model_dump() for f in self.fields]
        if self.candidates is not None:
            error["candidates"] = self.candidates
        error.update(self.extra)
        return {"error": error}

    @classmethod
    def file_rejected(cls, reason: str) -> "AppError":
        base = ERROR_CODES["FILE_REJECTED"][1]
        return cls("FILE_REJECTED", message=f"{base} {FILE_REJECTED_MESSAGES[reason]}",
                   extra={"reason": reason})


class ErrorBodySchema(BaseModel):
    code: str
    message: str
    fields: list[FieldError] | None = None
    candidates: list[dict[str, Any]] | None = None
    # Fitur 002 (contracts 002 §1).
    reason: str | None = None
    row_numbers: list[int] | None = None
    total: int | None = None
    previous_batch: dict[str, Any] | None = None
    # Fitur 003 (contracts 003 §1).
    violations: list[dict[str, Any]] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorBodySchema


_STATUS_DESCRIPTIONS: dict[int, str] = {
    401: "Belum masuk, sesi berakhir, atau kredensial salah",
    403: "Peran tidak memiliki akses",
    404: "Data tidak ditemukan atau di luar cakupan akses",
    409: "Konflik revisi, perlu peninjauan duplikat, atau status impor berubah",
    413: "Ukuran berkas melebihi 10 MB",
    422: "Kesalahan validasi, berkas ditolak, atau kunci idempotensi dipakai ulang",
    503: "Layanan basis data tidak tersedia",
}


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Daftar respons kesalahan kontrak untuk OpenAPI (KT-47, T099)."""
    return {
        status: {"model": ErrorEnvelope, "description": _STATUS_DESCRIPTIONS[status]}
        for status in statuses
    }
