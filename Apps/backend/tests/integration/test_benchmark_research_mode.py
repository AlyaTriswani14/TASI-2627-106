"""Uji integrasi penolakan mode research (fitur 003 T096; US4 #3, SC-009, quickstart §5)."""

import uuid

import pytest

from app.models.benchmark import ModelCall
from app.services.standardization import build_indexes, kbli_ingest
from tests.conftest import World
from tests.fixtures import manifest_builder as builder


@pytest.fixture
def research_client(world: World, as_user, monkeypatch):
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()
    client = as_user(world.users.staf)
    # Daftarkan saat demo agar tersedia; kemudian uji POST run di mode research.
    reg_dev = client.post(
        "/api/benchmark/manifests",
        json={"directory": "synthetic", "filename": builder.SMALL_FILE, "kind": "PENGEMBANGAN"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert reg_dev.status_code == 201
    manifest_id = reg_dev.json()["id"]
    monkeypatch.setenv("APP_MODE", "research")
    from app.settings import get_settings

    get_settings.cache_clear()
    try:
        yield world, client, manifest_id
    finally:
        monkeypatch.delenv("APP_MODE", raising=False)
        get_settings.cache_clear()


def _post_run(client, manifest_id: str, **overrides) -> dict:
    body = {
        "manifest_id": manifest_id,
        "conditions": ["P1"],
        "k_values": [5],
        "fusion": {"method": "RRF", "rrf_c": 60, "linear_weight_bm25": None, "pool_size": 100},
        "retrieval_mode": "HIBRIDA",
        "adapter": {"kind": "SIMULASI", "simulation_scenario": "NORMAL"},
        "prompt_file": "kbli-p1-v0.txt",
        "temperature": 0.0,
        "repeats": 0,
        "consistency_samples": 0,
        "sample_temperature": None,
        "fewshot_count": None,
        "fewshot_seed": None,
        "glossary": {"source": "AKTIF"},
        "timeout_seconds": 60,
        "max_retries": 2,
    }
    body.update(overrides)
    resp = client.post(
        "/api/benchmark/runs",
        json=body,
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_research_mode_rejects_simulation_synthetic_and_unverified_kbli(research_client) -> None:
    world, client, manifest_id = research_client
    run = _post_run(client, manifest_id, conditions=["P1", "P2a"])
    assert run["status"] == "DITOLAK"
    codes = {r["code"] for r in run["rejection_reasons"]}
    assert {
        "KAMUS_BELUM_DICOCOKKAN",
        "ADAPTER_SIMULASI_RESEARCH",
        "EMBEDDING_SIMULASI_RESEARCH",
        "VECTOR_BACKEND_RESEARCH",
        "DATASET_SINTETIS_RESEARCH",
        "JUMLAH_MANIFEST_BUKAN_100",
        "DAFTAR_ID_UJI_TIDAK_ADA",
        "GLOSARIUM_MENUNGGU_DOKUMEN_DINAS",
    } <= codes
    assert (
        world.session.query(ModelCall).filter(ModelCall.run_id == uuid.UUID(run["id"])).count() == 0
    )


def test_research_mode_rejects_bm25_saja_for_p1_and_synthetic_test_id_list(
    research_client,
) -> None:
    world, client, manifest_id = research_client
    reg_list = client.post(
        "/api/benchmark/manifests",
        json={
            "directory": "synthetic",
            "filename": builder.TEST_ID_LIST_FILE,
            "kind": "DAFTAR_ID_UJI",
        },
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert reg_list.status_code == 201

    run = _post_run(client, manifest_id, conditions=["P1"], retrieval_mode="BM25_SAJA")
    assert run["status"] == "DITOLAK"
    codes = {r["code"] for r in run["rejection_reasons"]}
    assert "BM25_SAJA_RESEARCH" in codes
    assert "DAFTAR_ID_UJI_SINTETIS_RESEARCH" in codes
    assert (
        world.session.query(ModelCall).filter(ModelCall.run_id == uuid.UUID(run["id"])).count() == 0
    )


def test_research_mode_b0_only_not_hit_by_embedding_or_vector_backend(research_client) -> None:
    _, client, manifest_id = research_client
    run = _post_run(
        client, manifest_id, conditions=["B0"], retrieval_mode="BM25_SAJA", prompt_file=None
    )
    assert run["status"] == "DITOLAK"
    codes = {r["code"] for r in run["rejection_reasons"]}
    assert "EMBEDDING_SIMULASI_RESEARCH" not in codes
    assert "VECTOR_BACKEND_RESEARCH" not in codes
    assert "BM25_SAJA_RESEARCH" not in codes
    assert "DATASET_SINTETIS_RESEARCH" in codes
