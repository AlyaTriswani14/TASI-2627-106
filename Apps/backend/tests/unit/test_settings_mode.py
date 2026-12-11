"""Mode research ditolak saat start bila wilayah contoh/standardisasi simulasi (T030; FR-036)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.settings import ResearchModeError, Settings, ensure_mode_allowed


def test_research_rejects_example_region_and_simulation() -> None:
    with pytest.raises(ResearchModeError) as info:
        ensure_mode_allowed("research", region_is_example=True, standardization_simulated=True)
    message = str(info.value)
    assert "mode penelitian" in message
    assert "referensi wilayah contoh" in message
    assert "standardisasi simulasi" in message


@pytest.mark.parametrize(
    ("region_is_example", "simulated"), [(True, False), (False, True), (None, False)]
)
def test_research_rejects_any_single_problem(
    region_is_example: bool | None, simulated: bool
) -> None:
    with pytest.raises(ResearchModeError):
        ensure_mode_allowed(
            "research", region_is_example=region_is_example, standardization_simulated=simulated
        )


def test_research_allowed_only_with_official_region_and_real_standardization() -> None:
    ensure_mode_allowed("research", region_is_example=False, standardization_simulated=False)


@pytest.mark.parametrize("mode", ["demo", "development"])
def test_demo_and_development_start_normally(mode: str) -> None:
    ensure_mode_allowed(mode, region_is_example=True, standardization_simulated=True)


def _settings(mode: str) -> Settings:
    return Settings(APP_MODE=mode, DATABASE_URL="postgresql+psycopg://tidak-dipakai/x")


def test_app_startup_fails_in_research_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_main, "get_settings", lambda: _settings("research"))
    monkeypatch.setattr(app_main, "active_region_is_example", lambda: True)
    with pytest.raises(ResearchModeError), TestClient(app_main.create_app()):
        pass


@pytest.mark.parametrize("mode", ["demo", "development"])
def test_app_startup_normal_without_database_check(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setattr(app_main, "get_settings", lambda: _settings(mode))
    monkeypatch.setattr(
        app_main, "active_region_is_example", lambda: pytest.fail("tidak perlu cek basis data")
    )
    with TestClient(app_main.create_app()):
        pass


# --- Fitur 003 (T017; quickstart §1, research R11, R15) ----------------------------------------

def _settings_003(**values: object) -> Settings:
    # `_env_file=None`: nilai bawaan diuji tanpa terpengaruh Apps/.env lokal.
    return Settings(_env_file=None, DATABASE_URL="postgresql+psycopg://tidak-dipakai/x", **values)


def test_fitur_003_defaults() -> None:
    settings = _settings_003()
    assert settings.BENCHMARK_WORKER_ENABLED is True
    assert settings.BENCHMARK_MANIFEST_DIRS == ["synthetic", "benchmark-local"]
    assert settings.MODEL_TIMEOUT_SECONDS == 60
    assert settings.MODEL_MAX_RETRIES == 2
    assert settings.LOCAL_MODEL_BASE_URL is None and settings.LOCAL_MODEL_NAME is None
    assert settings.PROPRIETARY_API_BASE_URL is None
    assert settings.PROPRIETARY_API_KEY is None
    assert settings.PROPRIETARY_MODEL_NAME is None


def test_empty_model_settings_become_none() -> None:
    settings = _settings_003(LOCAL_MODEL_BASE_URL="", LOCAL_MODEL_NAME=" ",
                             PROPRIETARY_API_KEY="", PROPRIETARY_MODEL_NAME="")
    assert settings.LOCAL_MODEL_BASE_URL is None and settings.LOCAL_MODEL_NAME is None
    assert settings.PROPRIETARY_API_KEY is None and settings.PROPRIETARY_MODEL_NAME is None


@pytest.mark.parametrize("value", [-1, 6, 10])
def test_model_max_retries_limited_0_to_5(value: int) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _settings_003(MODEL_MAX_RETRIES=value)


@pytest.mark.parametrize("value", [0, 5])
def test_model_max_retries_bounds_allowed(value: int) -> None:
    assert _settings_003(MODEL_MAX_RETRIES=value).MODEL_MAX_RETRIES == value


def test_model_timeout_must_be_positive() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _settings_003(MODEL_TIMEOUT_SECONDS=0)


def test_proprietary_api_key_is_secret() -> None:
    from pydantic import SecretStr

    secret = "kunci-penanda-rahasia-003"
    settings = _settings_003(PROPRIETARY_API_KEY=secret)
    assert isinstance(settings.PROPRIETARY_API_KEY, SecretStr)
    assert settings.PROPRIETARY_API_KEY.get_secret_value() == secret
    assert secret not in repr(settings)
    assert secret not in str(settings)
    assert secret not in settings.model_dump_json()


def test_manifest_dirs_parsed_from_comma_list() -> None:
    settings = _settings_003(BENCHMARK_MANIFEST_DIRS="synthetic")
    assert settings.BENCHMARK_MANIFEST_DIRS == ["synthetic"]
    settings = _settings_003(BENCHMARK_MANIFEST_DIRS=" synthetic , benchmark-local ")
    assert settings.BENCHMARK_MANIFEST_DIRS == ["synthetic", "benchmark-local"]


@pytest.mark.parametrize("value", ["private", "synthetic,raw", "../data", r"C:\data"])
def test_manifest_dirs_only_known_keys(value: str) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _settings_003(BENCHMARK_MANIFEST_DIRS=value)


def test_manifest_dirs_map_to_data_folders() -> None:
    from app.settings import MANIFEST_DIRECTORIES

    data_dir = Path(__file__).resolve().parents[3] / "data"
    assert MANIFEST_DIRECTORIES == {
        "synthetic": data_dir / "synthetic",
        "benchmark-local": data_dir / "benchmark-local",
    }
    settings = _settings_003(BENCHMARK_MANIFEST_DIRS="synthetic")
    assert settings.manifest_directories() == {"synthetic": data_dir / "synthetic"}
