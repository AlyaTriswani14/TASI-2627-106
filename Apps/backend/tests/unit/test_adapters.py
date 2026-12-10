"""Uji unit adapter model (fitur 003 T088; R11, FR-023–FR-026)."""

import json

import pytest

from app.services.standardization import adapters
from app.settings import Settings


def _req(
    record_id: str = "DEV-0001",
    *,
    condition: str = "P1",
    call_kind: str = "UTAMA",
    attempt: int = 1,
    sample_index: int | None = None,
    candidates: list[dict] | None = None,
    record_index: int | None = None,
) -> adapters.AdapterRequest:
    return adapters.AdapterRequest(
        record_id=record_id,
        condition=condition,
        call_kind=call_kind,
        attempt=attempt,
        sample_index=sample_index,
        prompt="prompt uji",
        candidates=(
            [{"rank": 1, "code": "10794", "title": "Industri Makanan Lainnya"}]
            if candidates is None
            else candidates
        ),
        temperature=0.0,
        timeout_seconds=60,
        record_index=record_index,
    )


def test_simulation_adapter_is_deterministic_per_record_call_and_sample() -> None:
    adapter = adapters.SimulatedModelAdapter(scenario="NORMAL")
    req1 = _req("DEV-0007", call_kind="UTAMA", sample_index=None)
    req2 = _req("DEV-0007", call_kind="UTAMA", sample_index=None)
    assert adapter.generate(req1) == adapter.generate(req2)

    s1 = adapter.generate(_req("DEV-0007", call_kind="SAMPEL_KONSISTENSI", sample_index=1))
    s2 = adapter.generate(_req("DEV-0007", call_kind="SAMPEL_KONSISTENSI", sample_index=1))
    assert s1 == s2


def test_all_nine_simulation_scenarios() -> None:
    assert set(adapters.SIMULATION_SCENARIOS) == {
        "NORMAL",
        "JSON_RUSAK",
        "KODE_LUAR_KAMUS",
        "KODE_LUAR_KANDIDAT",
        "HIERARKI_SALAH",
        "ALASAN_PANJANG",
        "TIMEOUT_SEKALI",
        "TANPA_TOKEN",
        "ABSTAIN",
    }

    normal = adapters.SimulatedModelAdapter("NORMAL").generate(_req())
    assert normal.status == "BERHASIL"
    assert json.loads(normal.raw_text)["kode_kbli"] == "10794"
    assert normal.tokens_in is not None and normal.tokens_out is not None

    broken = adapters.SimulatedModelAdapter("JSON_RUSAK").generate(_req())
    assert broken.status == "BERHASIL"
    with pytest.raises(json.JSONDecodeError):
        json.loads(broken.raw_text)

    out_dict = json.loads(
        adapters.SimulatedModelAdapter("KODE_LUAR_KAMUS").generate(_req()).raw_text
    )
    assert out_dict["kode_kbli"] == "99999"

    out_cand = json.loads(
        adapters.SimulatedModelAdapter("KODE_LUAR_KANDIDAT").generate(_req()).raw_text
    )
    assert out_cand["kode_kbli"] != "10794"

    bad_hier = json.loads(
        adapters.SimulatedModelAdapter("HIERARKI_SALAH").generate(_req()).raw_text
    )
    assert bad_hier["kode_kbli"][:2] != bad_hier["golongan_pokok"]

    long_reason = json.loads(
        adapters.SimulatedModelAdapter("ALASAN_PANJANG").generate(_req()).raw_text
    )
    assert long_reason["alasan"].count(".") >= 3

    timeout_adapter = adapters.SimulatedModelAdapter("TIMEOUT_SEKALI")
    t1 = timeout_adapter.generate(_req(attempt=1))
    t2 = timeout_adapter.generate(_req(attempt=2))
    assert t1.status == "TIMEOUT"
    assert t2.status == "BERHASIL"

    no_tok = adapters.SimulatedModelAdapter("TANPA_TOKEN").generate(_req())
    assert no_tok.status == "BERHASIL"
    assert no_tok.tokens_in is None and no_tok.tokens_out is None
    assert no_tok.token_null_reason == "tidak dilaporkan adapter"

    abstain = json.loads(adapters.SimulatedModelAdapter("ABSTAIN").generate(_req()).raw_text)
    assert abstain["kode_kbli"] is None
    assert abstain["status"] == "PERLU_VERIFIKASI"


def test_modulo_scenario_mixing_is_deterministic() -> None:
    mixed = adapters.SimulatedModelAdapter(scenarios=["NORMAL", "ABSTAIN", "JSON_RUSAK"])
    r0 = mixed.generate(_req("DEV-0001", record_index=0))
    r1 = mixed.generate(_req("DEV-0002", record_index=1))
    r2 = mixed.generate(_req("DEV-0003", record_index=2))
    r3 = mixed.generate(_req("DEV-0004", record_index=3))
    assert json.loads(r0.raw_text)["status"] == "TERKODE"
    assert json.loads(r1.raw_text)["status"] == "PERLU_VERIFIKASI"
    with pytest.raises(json.JSONDecodeError):
        json.loads(r2.raw_text)
    assert json.loads(r3.raw_text)["status"] == "TERKODE"


def test_adapter_metadata_exposed() -> None:
    sim = adapters.SimulatedModelAdapter("NORMAL")
    assert sim.kind == "SIMULASI"
    assert sim.name == "simulasi-v1"
    assert sim.model_version
    assert sim.is_simulated is True
    assert sim.status() == "SIAP"
    params = sim.params(_req())
    assert params["temperature"] == 0.0
    assert params["timeout_seconds"] == 60


def test_local_and_proprietary_statuses_without_network() -> None:
    s_empty = Settings(DATABASE_URL="postgresql+psycopg://u:p@127.0.0.1:5432/umkm")
    local_empty = adapters.build_adapter("OPEN_WEIGHT_LOKAL", s_empty)
    prop_empty = adapters.build_adapter("PROPRIETARY", s_empty)
    assert local_empty.status() == "TIDAK_DIKONFIGURASI"
    assert prop_empty.status() == "TIDAK_DIKONFIGURASI"

    s_filled = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@127.0.0.1:5432/umkm",
        LOCAL_MODEL_BASE_URL="http://127.0.0.1:11434",
        LOCAL_MODEL_NAME="qwen-lokal",
        PROPRIETARY_API_BASE_URL="https://api.example.invalid/v1",
        PROPRIETARY_API_KEY="rahasia-super-ketat",
        PROPRIETARY_MODEL_NAME="model-prop",
    )
    local_filled = adapters.build_adapter("OPEN_WEIGHT_LOKAL", s_filled)
    prop_filled = adapters.build_adapter("PROPRIETARY", s_filled)
    assert local_filled.status() == "BELUM_DIIMPLEMENTASI"
    assert prop_filled.status() == "BELUM_DIIMPLEMENTASI"

    with pytest.raises(adapters.AdapterNotReadyError):
        local_filled.generate(_req())
    with pytest.raises(adapters.AdapterNotReadyError):
        prop_filled.generate(_req())


def test_credentials_and_urls_never_serialized_and_no_fallback() -> None:
    s_filled = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@127.0.0.1:5432/umkm",
        LOCAL_MODEL_BASE_URL="http://127.0.0.1:11434",
        LOCAL_MODEL_NAME="qwen-lokal",
        PROPRIETARY_API_BASE_URL="https://api.example.invalid/v1",
        PROPRIETARY_API_KEY="rahasia-super-ketat",
        PROPRIETARY_MODEL_NAME="model-prop",
    )
    prop = adapters.build_adapter("PROPRIETARY", s_filled)
    dumped = json.dumps(
        {
            "repr": repr(prop),
            "params": prop.params(_req()),
            "options": adapters.adapter_options(s_filled),
        }
    )
    assert "rahasia-super-ketat" not in dumped
    assert "11434" not in dumped
    assert "api.example.invalid" not in dumped

    # Tidak ada pengalihan otomatis: kegagalan lokal tetap AdapterNotReadyError (tanpa fallback).
    local = adapters.build_adapter("OPEN_WEIGHT_LOKAL", s_filled)
    assert local.kind == "OPEN_WEIGHT_LOKAL"
    with pytest.raises(adapters.AdapterNotReadyError):
        local.generate(_req())
