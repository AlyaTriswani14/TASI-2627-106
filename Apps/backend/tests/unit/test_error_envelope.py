"""Amplop kesalahan dan jalur gagal validasi (T009; contracts/api.md §1, research R7).

Tanpa basis data: rute uji ditambahkan pada aplikasi dari `create_app()`.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import Field

from app.main import create_app
from app.schemas.errors import ERROR_CODES, NOT_FOUND_MESSAGE, AppError, StrictModel

# Penanda yang tidak boleh muncul di respons kesalahan (mewakili NIK, nama, kata sandi).
SENTINEL_NIK = "0999777766665555"
SENTINEL_NAME = "Pengusaha Penanda Rahasia"
SENTINEL_SECRET = "KataSandiPenanda!42"


class SampleBody(StrictModel):
    owner_name: str
    capital_idr: int = Field(ge=0)
    nik: str | None = Field(default=None, pattern=r"^\d{16}$")
    has_nib: bool | None = None


def _app() -> FastAPI:
    app = create_app()

    @app.post("/api/_uji/validasi")
    def _validate(body: SampleBody) -> dict:
        return {"ok": True}

    @app.get("/api/_uji/galat/{code}")
    def _raise(code: str) -> dict:
        raise AppError(code)

    @app.get("/api/_uji/tidak-ditemukan")
    def _not_found() -> dict:
        raise AppError.not_found()

    return app


@pytest.fixture(scope="module")
def client() -> TestClient:
    # Tanpa `with`: lifespan tidak dijalankan sehingga tidak ada koneksi basis data.
    return TestClient(_app())


# Tabel contracts/api.md §1 (disalin apa adanya).
CONTRACT = {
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
    # Fitur 002 (specs/002-impor-dan-kualitas-data/contracts/api.md §1).
    "FILE_REJECTED": (422, "Berkas tidak dapat diimpor."),
    "FILE_TOO_LARGE": (413, "Ukuran berkas melebihi 10 MB."),
    "REIMPORT_CONFIRMATION_REQUIRED": (409, "Berkas dan sheet ini sudah pernah diimpor."),
    "ROWS_UNRESOLVED": (
        409,
        "Masih ada baris bermasalah. Perbaiki atau kecualikan sebelum konfirmasi.",
    ),
    "BATCH_STATE_CONFLICT": (409, "Status impor sudah berubah. Muat ulang halaman."),
    # Fitur 003 (specs/003-kamus-kbli-dan-benchmark/contracts/api.md §1; T030).
    "KBLI_NOT_FOUND": (404, "Kode tidak ditemukan pada KBLI 2025."),
    "KBLI_NOT_LOADED": (503, "Kamus KBLI 2025 belum dimuat."),
    "MANIFEST_REJECTED": (422, "Manifest tidak dapat didaftarkan."),
    "RUN_NOT_FOUND": (404, "Run tidak ditemukan."),
}


def test_error_codes_match_contract() -> None:
    assert ERROR_CODES == CONTRACT
    assert NOT_FOUND_MESSAGE == "Data tidak ditemukan atau Anda tidak berhak mengaksesnya."


@pytest.mark.parametrize("code", sorted(CONTRACT))
def test_app_error_envelope_per_code(client: TestClient, code: str) -> None:
    response = client.get(f"/api/_uji/galat/{code}")
    status, message = CONTRACT[code]
    assert response.status_code == status
    # Tanpa `fields`/`candidates` bila tidak diisi.
    assert response.json() == {"error": {"code": code, "message": message}}


def test_not_found_is_access_denied_404(client: TestClient) -> None:
    response = client.get("/api/_uji/tidak-ditemukan")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "ACCESS_DENIED", "message": NOT_FOUND_MESSAGE}
    }


def test_file_rejected_carries_reason_without_file_details() -> None:
    error = AppError.file_rejected("TERLALU_BANYAK_BARIS")
    body = error.body()["error"]
    assert body["code"] == "FILE_REJECTED" and body["reason"] == "TERLALU_BANYAK_BARIS"
    assert body["message"].startswith("Berkas tidak dapat diimpor. ")
    # Alasan berkas bukan alasan penolakan akses: tidak memicu log `access_denied`.
    assert error.reason is None


def test_rows_unresolved_extra_fields() -> None:
    error = AppError("ROWS_UNRESOLVED", extra={"row_numbers": [6, 7], "total": 2})
    assert error.body()["error"]["row_numbers"] == [6, 7]
    assert error.body()["error"]["total"] == 2


def test_body_includes_fields_and_candidates_only_when_given() -> None:
    error = AppError("DUPLICATE_REVIEW_REQUIRED", candidates=[{"id": "x"}])
    assert error.body()["error"]["candidates"] == [{"id": "x"}]
    assert "fields" not in error.body()["error"]


def _fields(response) -> dict[str, str]:
    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "Periksa kembali isian yang ditandai."
    return {f["field"]: f["message"] for f in body["error"]["fields"]}


def test_validation_error_lists_each_field_in_indonesian(client: TestClient) -> None:
    response = client.post(
        "/api/_uji/validasi",
        json={"capital_idr": -5, "nik": "123", "has_nib": "mungkin"},
    )
    assert _fields(response) == {
        "owner_name": "Isian ini wajib diisi.",
        "capital_idr": "Tidak boleh bernilai negatif.",
        "nik": "Format tidak sesuai.",
        "has_nib": "Harus ya atau tidak.",
    }


def test_unknown_attribute_rejected_by_extra_forbid(client: TestClient) -> None:
    response = client.post(
        "/api/_uji/validasi",
        json={"owner_name": "Pengusaha Uji", "capital_idr": 1, "kolom_lain": "x"},
    )
    assert _fields(response) == {"kolom_lain": "Isian ini tidak dikenal."}


def test_non_integer_capital_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/_uji/validasi", json={"owner_name": "Pengusaha Uji", "capital_idr": "dua juta"}
    )
    assert _fields(response) == {"capital_idr": "Harus bilangan bulat."}


def test_invalid_json_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/_uji/validasi",
        content=b'{"owner_name": ',
        headers={"Content-Type": "application/json"},
    )
    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "Isi permintaan bukan JSON yang sah." in {f["message"] for f in body["error"]["fields"]}


def test_validation_response_never_echoes_input(client: TestClient) -> None:
    # Setiap penanda dikirim pada isian yang gagal validasi, termasuk atribut tak dikenal.
    response = client.post(
        "/api/_uji/validasi",
        json={
            "owner_name": 12345,
            "capital_idr": SENTINEL_NAME,
            "nik": SENTINEL_NIK + "9",
            "password": SENTINEL_SECRET,
            "has_nib": SENTINEL_NAME,
        },
    )
    assert response.status_code == 422
    text = response.text
    for sentinel in (SENTINEL_NIK, SENTINEL_NAME, SENTINEL_SECRET, "12345"):
        assert sentinel not in text
    # Hanya kunci `field` dan `message` per isian; tidak ada `input`/`ctx` bawaan Pydantic.
    for item in response.json()["error"]["fields"]:
        assert set(item) == {"field", "message"}


def test_manifest_rejected_carries_violations() -> None:
    """Fitur 003 (kontrak §1): `violations[]` berisi kode, pesan, ID pseudonim, dan total."""
    violation = {"code": "ID_GANDA", "message": "ID record muncul lebih dari sekali.",
                 "record_ids": ["DEV-0002"], "total": 1}
    error = AppError("MANIFEST_REJECTED", extra={"violations": [violation]})
    body = error.body()["error"]
    assert body["code"] == "MANIFEST_REJECTED"
    assert body["message"] == "Manifest tidak dapat didaftarkan."
    assert body["violations"] == [violation]
