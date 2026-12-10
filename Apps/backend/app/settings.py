"""Pengaturan aplikasi dari variabel lingkungan atau Apps/.env (research R11, R18).

Fitur 003 (quickstart §1, research R11, R15; T027): worker benchmark, folder manifest, batas waktu
dan percobaan ulang model, serta konfigurasi model lokal/proprietary. Kunci API memakai
`SecretStr` dan tidak pernah tampil di `repr`/`model_dump_json`.
Nilai kosong berarti belum dikonfigurasi.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# Kunci folder manifest -> folder di server (R14, KT-139). Hanya kedua kunci ini yang dikenal;
# path bebas tidak pernah diterima dari pengaturan atau permintaan.
ManifestDirKey = Literal["synthetic", "benchmark-local"]
MANIFEST_DIRECTORIES: dict[str, Path] = {
    "synthetic": DATA_DIR / "synthetic",
    "benchmark-local": DATA_DIR / "benchmark-local",
}

# Aturan sementara, menunggu keputusan dinas (FR-010, research R11).
DEFAULT_REQUIRED_SUBMIT_FIELDS = [
    "owner_name",
    "district_code",
    "village_code",
    "business_type_raw",
    "capital_idr",
    "nik",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    APP_MODE: Literal["demo", "development", "research"] = "demo"
    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None
    SESSION_TTL_HOURS: int = 8
    REQUIRED_SUBMIT_FIELDS: Annotated[list[str], NoDecode] = DEFAULT_REQUIRED_SUBMIT_FIELDS
    COOKIE_SECURE: bool = False
    SEED_DEMO_PASSWORD: str | None = None

    # Fitur 003. Kosong = TIDAK_DIKONFIGURASI (menunggu model dipilih, panduan §14).
    BENCHMARK_WORKER_ENABLED: bool = True
    BENCHMARK_MANIFEST_DIRS: Annotated[list[ManifestDirKey], NoDecode] = [
        "synthetic",
        "benchmark-local",
    ]
    MODEL_TIMEOUT_SECONDS: int = Field(default=60, gt=0)
    MODEL_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    LOCAL_MODEL_BASE_URL: str | None = None
    LOCAL_MODEL_NAME: str | None = None
    PROPRIETARY_API_BASE_URL: str | None = None
    PROPRIETARY_API_KEY: SecretStr | None = None
    PROPRIETARY_MODEL_NAME: str | None = None

    @field_validator("REQUIRED_SUBMIT_FIELDS", mode="before")
    @classmethod
    def _split_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("BENCHMARK_MANIFEST_DIRS", mode="before")
    @classmethod
    def _split_manifest_dirs(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator(
        "LOCAL_MODEL_BASE_URL",
        "LOCAL_MODEL_NAME",
        "PROPRIETARY_API_BASE_URL",
        "PROPRIETARY_API_KEY",
        "PROPRIETARY_MODEL_NAME",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    def manifest_directories(self) -> dict[str, Path]:
        """Folder manifest yang diizinkan pengaturan, dipetakan ke folder server."""
        return {key: MANIFEST_DIRECTORIES[key] for key in self.BENCHMARK_MANIFEST_DIRS}


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Fitur 001 hanya mengenal status standardisasi simulasi (FR-034, research R19).
STANDARDIZATION_SIMULATED = True
STANDARDIZATION = {"status": "SIMULASI", "label": "Simulasi — belum distandardisasi"}


class ResearchModeError(RuntimeError):
    """Mode penelitian tidak boleh berjalan dengan data contoh atau simulasi (FR-036)."""


def ensure_mode_allowed(
    mode: str, *, region_is_example: bool | None, standardization_simulated: bool
) -> None:
    """Tolak mode research bila wilayah aktif contoh/tidak ada atau standardisasi simulasi."""
    if mode != "research":
        return
    problems = []
    if region_is_example is None:
        problems.append("belum ada referensi wilayah aktif")
    elif region_is_example:
        problems.append("referensi wilayah contoh masih aktif")
    if standardization_simulated:
        problems.append("status standardisasi simulasi")
    if problems:
        raise ResearchModeError(
            "Aplikasi tidak dapat dijalankan pada mode penelitian: "
            + "; ".join(problems)
            + ". Referensi wilayah contoh dan standardisasi simulasi tidak boleh dipakai pada "
            "mode penelitian. Gunakan APP_MODE=demo atau development."
        )
