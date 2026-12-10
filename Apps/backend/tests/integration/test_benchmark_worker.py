"""Uji integrasi pekerja latar antrean run benchmark (fitur 003 T095; R15, FR-043)."""

import time
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app import db as app_db
from app.models.benchmark import BenchmarkRecordResult
from app.services.standardization import build_indexes, kbli_ingest, runner, worker
from tests.conftest import World
from tests.fixtures import manifest_builder as builder
from tests.integration import fitur003_rows as rows


def _create_b0_run(client, manifest_id: str) -> str:
    resp = client.post(
        "/api/benchmark/runs",
        json={
            "manifest_id": manifest_id,
            "conditions": ["B0"],
            "k_values": [5],
            "fusion": {"method": "RRF", "rrf_c": 60, "linear_weight_bm25": None, "pool_size": 100},
            "retrieval_mode": "BM25_SAJA",
            "adapter": {"kind": "SIMULASI", "simulation_scenario": "NORMAL"},
            "prompt_file": None,
            "temperature": 0.0,
            "repeats": 0,
            "consistency_samples": 0,
            "sample_temperature": None,
            "fewshot_count": None,
            "fewshot_seed": None,
            "glossary": {"source": "AKTIF"},
            "timeout_seconds": 60,
            "max_retries": 2,
        },
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@pytest.fixture
def worker_world(world: World, as_user):
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()
    client = as_user(world.users.staf)
    reg = client.post(
        "/api/benchmark/manifests",
        json={"directory": "synthetic", "filename": builder.SMALL_FILE, "kind": "PENGEMBANGAN"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert reg.status_code == 201
    return world, client, reg.json()["id"]


def test_queued_runs_processed_sequentially_and_single_running_enforced(worker_world) -> None:
    world, client, manifest_id = worker_world
    id1 = _create_b0_run(client, manifest_id)
    id2 = _create_b0_run(client, manifest_id)

    first = runner.process_next_run(app_db.new_session)
    assert str(first) == id1
    assert client.get(f"/api/benchmark/runs/{id1}").json()["status"] == "SELESAI"
    assert client.get(f"/api/benchmark/runs/{id2}").json()["status"] == "ANTRE"

    second = runner.process_next_run(app_db.new_session)
    assert str(second) == id2
    assert client.get(f"/api/benchmark/runs/{id2}").json()["status"] == "SELESAI"
    assert runner.process_next_run(app_db.new_session) is None

    # Indeks unik parsial menolak dua run BERJALAN bersamaan.
    mid = uuid.UUID(manifest_id)
    rows.insert_run(world.session, world.users.staf.id, mid, status="BERJALAN")
    world.session.commit()
    with pytest.raises(IntegrityError):
        rows.insert_run(world.session, world.users.staf.id, mid, status="BERJALAN")
        world.session.commit()
    world.session.rollback()


def test_unhandled_error_marks_failed_keeps_partial_results_and_hides_record_text(
    worker_world,
    monkeypatch,
) -> None:
    world, client, manifest_id = worker_world
    run_id = _create_b0_run(client, manifest_id)

    seen = 0
    real_retrieve = runner.retrieval.retrieve

    def _boom_on_third(*args, **kwargs):
        nonlocal seen
        seen += 1
        if seen == 3:
            raise RuntimeError("teks-rahasia-usaha-tidak-boleh-bocor")
        return real_retrieve(*args, **kwargs)

    monkeypatch.setattr(runner.retrieval, "retrieve", _boom_on_third)
    runner.process_next_run(app_db.new_session)

    detail = client.get(f"/api/benchmark/runs/{run_id}").json()
    assert detail["status"] == "GAGAL"
    assert detail["progress"] == {"done": 2, "total": 10}
    assert detail["error_summary"]
    assert "teks-rahasia-usaha-tidak-boleh-bocor" not in detail["error_summary"]

    saved_results = (
        world.session.query(BenchmarkRecordResult)
        .filter(BenchmarkRecordResult.run_id == uuid.UUID(run_id))
        .count()
    )
    assert saved_results == 2


def test_orphaned_running_run_recovered_as_failed_on_startup(worker_world) -> None:
    world, client, manifest_id = worker_world
    orphan_id = rows.insert_run(
        world.session, world.users.staf.id, uuid.UUID(manifest_id), status="BERJALAN"
    )
    world.session.commit()

    recovered = worker.recover_orphaned_runs(app_db.new_session)
    assert recovered == 1

    detail = client.get(f"/api/benchmark/runs/{orphan_id}").json()
    assert detail["status"] == "GAGAL"
    assert detail["error_summary"]


def test_real_worker_thread_processes_run_when_enabled(
    world: World,
    monkeypatch,
) -> None:
    from fastapi.testclient import TestClient

    from app.main import app
    from app.settings import get_settings
    from tests.conftest import TEST_PASSWORD

    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()

    monkeypatch.setenv("BENCHMARK_WORKER_ENABLED", "true")
    get_settings.cache_clear()
    try:
        with TestClient(app) as live_client:
            login = live_client.post(
                "/api/auth/login",
                json={"username": world.users.staf.username, "password": TEST_PASSWORD},
            )
            assert login.status_code == 200
            reg = live_client.post(
                "/api/benchmark/manifests",
                json={
                    "directory": "synthetic",
                    "filename": builder.SMALL_FILE,
                    "kind": "PENGEMBANGAN",
                },
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert reg.status_code == 201
            run_id = _create_b0_run(live_client, reg.json()["id"])

            deadline = time.monotonic() + 10.0
            status = "ANTRE"
            while time.monotonic() < deadline:
                status = live_client.get(f"/api/benchmark/runs/{run_id}").json()["status"]
                if status in ("SELESAI", "GAGAL", "DITOLAK"):
                    break
                time.sleep(0.05)
            assert status == "SELESAI"
    finally:
        monkeypatch.setenv("BENCHMARK_WORKER_ENABLED", "false")
        get_settings.cache_clear()
