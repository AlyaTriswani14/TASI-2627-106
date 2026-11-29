"""Amplop kesalahan JSON dan kode kesalahan (contracts/api.md §1, research R7)."""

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
