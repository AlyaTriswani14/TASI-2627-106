"""Uji integrasi log pemanggilan dan manifest run (fitur 003 T094; US5 #1–#5, FR-034–FR-036)."""

import uuid

import pytest
from sqlalchemy import select

from app import db as app_db
from app.models.benchmark import ModelCall
from app.services.standardization import build_indexes, kbli_ingest, prompts, runner
from tests.conftest import World
from tests.fixtures import manifest_builder as builder


def _register_small(client) -> str:
    resp = client.post(
        "/api/benchmark/manifests",
        json={"directory": "synthetic", "filename": builder.SMALL_FILE, "kind": "PENGEMBANGAN"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


@pytest.fixture
def staff(world: World, as_user):
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()
    return world, as_user(world.users.staf)


def _create_and_run(client, manifest_id: str, **overrides) -> dict:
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
    run_id = resp.json()["id"]
    runner.process_next_run(app_db.new_session)
    return client.get(f"/api/benchmark/runs/{run_id}").json()


def test_timeout_retry_logs_two_entries_within_max_retries(staff, world: World) -> None:
    _, client = staff
    manifest_id = _register_small(client)
    run = _create_and_run(
        client,
        manifest_id,
        adapter={"kind": "SIMULASI", "simulation_scenario": "TIMEOUT_SEKALI"},
        max_retries=2,
    )
    assert run["status"] == "SELESAI"

    calls = world.session.scalars(
        select(ModelCall)
        .where(ModelCall.run_id == uuid.UUID(run["id"]))
        .order_by(ModelCall.created_at)
    ).all()
    llm_calls = [c for c in calls if c.call_kind != "EMBEDDING_KUERI"]
    # 10 record × (1 UTAMA TIMEOUT + 1 RETRY BERHASIL) = 20.
    assert len(llm_calls) == 20
    assert any(
        c.call_kind == "UTAMA" and c.status == "TIMEOUT" and c.attempt == 1 for c in llm_calls
    )
    assert any(
        c.call_kind == "RETRY" and c.status == "BERHASIL" and c.attempt == 2 for c in llm_calls
    )
    assert all(c.attempt <= 3 for c in llm_calls)
    assert all(c.cache_used is False for c in calls)
    assert all(c.status and c.duration_ms >= 0 for c in calls)


def test_tanpa_token_and_cost_null_reasons_recorded(staff, world: World) -> None:
    _, client = staff
    manifest_id = _register_small(client)
    run = _create_and_run(
        client,
        manifest_id,
        adapter={"kind": "SIMULASI", "simulation_scenario": "TANPA_TOKEN"},
    )
    calls = world.session.scalars(
        select(ModelCall).where(ModelCall.run_id == uuid.UUID(run["id"]))
    ).all()
    emb_calls = [c for c in calls if c.call_kind == "EMBEDDING_KUERI"]
    llm_calls = [c for c in calls if c.call_kind != "EMBEDDING_KUERI"]
    assert len(emb_calls) > 0
    assert all(
        c.tokens_in is None and c.token_null_reason == "tidak dilaporkan adapter" for c in llm_calls
    )
    assert all(
        c.cost is None and c.cost_null_reason == "tarif bertanggal belum tersedia" for c in calls
    )


def test_repeats_and_consistency_samples_logged_separately_without_cache(
    staff, world: World
) -> None:
    _, client = staff
    manifest_id = _register_small(client)
    run = _create_and_run(
        client,
        manifest_id,
        repeats=2,
        consistency_samples=3,
        sample_temperature=0.7,
    )
    calls = world.session.scalars(
        select(ModelCall).where(ModelCall.run_id == uuid.UUID(run["id"]))
    ).all()
    by_kind = {}
    for c in calls:
        by_kind[c.call_kind] = by_kind.get(c.call_kind, 0) + 1
    assert by_kind["UTAMA"] == 10
    assert by_kind["ULANGAN"] == 20
    assert by_kind["SAMPEL_KONSISTENSI"] == 30
    assert all(c.cache_used is False for c in calls)


def test_run_manifest_provenance_and_checksum_changes_with_prompt(
    staff,
    tmp_path,
    monkeypatch,
) -> None:
    _, client = staff
    manifest_id = _register_small(client)

    run1 = _create_and_run(client, manifest_id)
    m1 = client.get(f"/api/benchmark/runs/{run1['id']}/manifest")
    assert m1.status_code == 200
    assert "attachment" in m1.headers["content-disposition"]
    doc1 = m1.json()
    for key in (
        "label",
        "kbli_version",
        "indexes",
        "vector_backend",
        "adapter",
        "prompts",
        "glossary",
        "versions",
        "config",
    ):
        assert key in doc1
    assert doc1["versions"] == {
        "normalizer": "teks-v1",
        "masking": "penyamaran-v1",
        "validator": "validator-v1",
    }

    # Ubah satu karakter pada prompt salinan di direktori sementara -> checksum prompt berbeda.
    pdir = tmp_path / "prompts"
    pdir.mkdir()
    orig = (prompts.PROMPTS_DIR / "kbli-p1-v0.txt").read_text(encoding="utf-8")
    (pdir / "kbli-p1-v0.txt").write_text(orig + " ", encoding="utf-8")
    monkeypatch.setattr(prompts, "PROMPTS_DIR", pdir)

    run2 = _create_and_run(client, manifest_id)
    doc2 = client.get(f"/api/benchmark/runs/{run2['id']}/manifest").json()
    assert doc1["prompts"][0]["sha256"] != doc2["prompts"][0]["sha256"]
