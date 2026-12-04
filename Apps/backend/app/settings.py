"""Pengaturan aplikasi dari variabel lingkungan atau Apps/.env (research R11, R18)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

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

    @field_validator("REQUIRED_SUBMIT_FIELDS", mode="before")
    @classmethod
    def _split_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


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
