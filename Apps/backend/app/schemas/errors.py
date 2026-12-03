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
    ) -> None:
        default_status, default_message = ERROR_CODES[code]
        self.code = code
        self.status = status or default_status
        self.message = message or default_message
        self.fields = fields
        self.candidates = candidates
        # Alasan penolakan untuk log operasional saja; tidak pernah masuk respons (FR-029a).
        self.reason = reason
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
        return {"error": error}


class ErrorBodySchema(BaseModel):
    code: str
    message: str
    fields: list[FieldError] | None = None
    candidates: list[dict[str, Any]] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorBodySchema


_STATUS_DESCRIPTIONS: dict[int, str] = {
    401: "Belum masuk, sesi berakhir, atau kredensial salah",
    403: "Peran tidak memiliki akses",
    404: "Data tidak ditemukan atau di luar cakupan akses",
    409: "Konflik revisi atau perlu peninjauan duplikat",
    422: "Kesalahan validasi atau kunci idempotensi dipakai ulang",
    503: "Layanan basis data tidak tersedia",
}


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Daftar respons kesalahan kontrak untuk OpenAPI (KT-47, T099)."""
    return {
        status: {"model": ErrorEnvelope, "description": _STATUS_DESCRIPTIONS[status]}
        for status in statuses
    }
