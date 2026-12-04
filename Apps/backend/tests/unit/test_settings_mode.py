"""Mode research ditolak saat start bila wilayah contoh/standardisasi simulasi (T030; FR-036)."""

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
