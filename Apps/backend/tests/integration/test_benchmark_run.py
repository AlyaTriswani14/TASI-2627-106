"""Uji integrasi runner benchmark pengembangan (fitur 003 T093; US4 #1–#2, #4–#8, FR-029–FR-035)."""

import json
import uuid

import pytest
from sqlalchemy import select

from app import db as app_db
from app import settings as settings_mod
from app.models.benchmark import ModelCall
from app.models.businesses import Business
from app.services.standardization import build_indexes, kbli_ingest, runner
from tests.conftest import World
from tests.fixtures import manifest_builder as builder


def _register(
    client, filename: str, *, kind: str = "PENGEMBANGAN", directory: str = "synthetic"
) -> str:
    resp = client.post(
        "/api/benchmark/manifests",
        json={"directory": directory, "filename": filename, "kind": kind},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _post_run(client, manifest_id: str, **overrides) -> tuple[int, dict]:
    body = {
        "manifest_id": manifest_id,
        "conditions": ["B0", "P1"],
        "k_values": [5, 10, 20],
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
    key = body.pop("idempotency_key", str(uuid.uuid4()))
    resp = client.post(
        "/api/benchmark/runs",
        json=body,
        headers={"Idempotency-Key": key},
    )
    return resp.status_code, resp.json()


@pytest.fixture
def bench_world(world: World, as_user):
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()
    return world, as_user(world.users.staf)


def _business_snapshot(session) -> list[tuple]:
    rows = session.execute(
        select(
            Business.id,
            Business.business_type_raw,
            Business.standardization_status,
        ).order_by(Business.id)
    ).all()
    return [tuple(r) for r in rows]


def test_run_b0_p1_completes_preserves_businesses_and_hides_sensitive_context(
    bench_world,
) -> None:
    world, client = bench_world
    before_biz = _business_snapshot(world.session)

    _register(client, builder.TEST_ID_LIST_FILE, kind="DAFTAR_ID_UJI")
    manifest_id = _register(client, builder.SMALL_FILE)

    key = str(uuid.uuid4())
    status, created = _post_run(client, manifest_id, idempotency_key=key)
    assert status == 201, created
    assert created["status"] == "ANTRE"
    assert created["is_simulated"] is True
    assert created["simulation_label"] == "simulasi/sintetis — bukan hasil penelitian"

    # Idempotency-Key yang sama mengembalikan run yang sama.
    status2, dup = _post_run(client, manifest_id, idempotency_key=key)
    assert status2 == 201
    assert dup["id"] == created["id"]

    processed_id = runner.process_next_run(app_db.new_session)
    assert str(processed_id) == created["id"]

    detail = client.get(f"/api/benchmark/runs/{created['id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "SELESAI"
    assert body["progress"] == {"done": 60, "total": 60}
    assert "pemenang" not in json.dumps(body).lower()
    assert "winner" not in json.dumps(body).lower()
    assert len(body["summary"]["configs"]) == 6

    # FR-041: tabel businesses tetap utuh.
    world.session.expire_all()
    assert _business_snapshot(world.session) == before_biz

    # Hasil per record tidak memuat nilai sensitif sintetis atau konteks_penyamaran.
    recs = client.get(f"/api/benchmark/runs/{created['id']}/records?page_size=50")
    assert recs.status_code == 200
    dump = recs.text
    assert "0800-1234" not in dump
    assert "09990000" not in dump
    assert "Ibu Contoh" not in dump
    assert "Bapak Contoh Sintetis" not in dump
    assert "Usaha Contoh Jaya" not in dump
    assert "konteks_penyamaran" not in dump


def test_b1_receives_no_candidates_and_unlabelled_returns_label_belum_tersedia(
    bench_world,
) -> None:
    _, client = bench_world
    _register(client, builder.TEST_ID_LIST_FILE, kind="DAFTAR_ID_UJI")
    manifest_id = _register(client, builder.UNLABELLED_FILE)

    status, created = _post_run(
        client,
        manifest_id,
        conditions=["B1"],
        k_values=[5],
        prompt_file="kbli-b1-v0.txt",
    )
    assert status == 201, created
    runner.process_next_run(app_db.new_session)

    detail = client.get(f"/api/benchmark/runs/{created['id']}").json()
    assert detail["status"] == "SELESAI"
    cfg = detail["summary"]["configs"][0]
    assert cfg["recall_at_k_major"]["status"] == "LABEL_BELUM_TERSEDIA"
    assert cfg["acc1_major"]["status"] == "LABEL_BELUM_TERSEDIA"
    assert cfg["acc1_class"]["status"] == "LABEL_BELUM_TERSEDIA"

    recs = client.get(f"/api/benchmark/runs/{created['id']}/records").json()["items"]
    assert all(r["retrieval_status"] == "TIDAK_DIJALANKAN" and r["candidates"] == [] for r in recs)
    assert any(r["predicted_class"] is not None for r in recs)


@pytest.mark.parametrize("fewshot_count", [3, 5, 8])
def test_p2b_excludes_fewshot_examples_from_all_configs(bench_world, fewshot_count: int) -> None:
    _, client = bench_world
    manifest_id = _register(client, builder.SMALL_FILE)
    status, created = _post_run(
        client,
        manifest_id,
        conditions=["B0", "P2b"],
        k_values=[5],
        fewshot_count=fewshot_count,
        fewshot_seed=123,
    )
    assert status == 201, created
    runner.process_next_run(app_db.new_session)

    detail = client.get(f"/api/benchmark/runs/{created['id']}").json()
    assert detail["status"] == "SELESAI"
    eval_set = detail["summary"]["evaluation_set"]
    assert eval_set["n_excluded"]["CONTOH_P2B"] == fewshot_count

    recs_b0 = client.get(
        f"/api/benchmark/runs/{created['id']}/records?config_key=B0|k=5|RRF&page_size=20"
    ).json()["items"]
    assert sum(1 for r in recs_b0 if r["exclusion_reason"] == "CONTOH_P2B") == fewshot_count


@pytest.mark.parametrize(
    ("scenario", "expected_violation"),
    [
        ("JSON_RUSAK", "JSON_TIDAK_VALID"),
        ("KODE_LUAR_KAMUS", "KODE_TIDAK_ADA_DI_KAMUS"),
        ("KODE_LUAR_KANDIDAT", "KODE_DI_LUAR_KANDIDAT"),
        ("HIERARKI_SALAH", "HIERARKI_TIDAK_COCOK"),
        ("ALASAN_PANJANG", "ALASAN_TERLALU_PANJANG"),
    ],
)
def test_simulation_error_scenarios_recorded_with_privacy_checked_raw_output(
    bench_world,
    scenario: str,
    expected_violation: str,
) -> None:
    _, client = bench_world
    manifest_id = _register(client, builder.SMALL_FILE)
    status, created = _post_run(
        client,
        manifest_id,
        conditions=["P1"],
        k_values=[5],
        adapter={"kind": "SIMULASI", "simulation_scenario": scenario},
    )
    assert status == 201
    runner.process_next_run(app_db.new_session)

    detail = client.get(f"/api/benchmark/runs/{created['id']}").json()
    assert detail["status"] == "SELESAI"
    failures = detail["summary"]["configs"][0]["failures"]
    assert failures.get(expected_violation, 0) > 0

    recs = client.get(f"/api/benchmark/runs/{created['id']}/records").json()["items"]
    assert all(expected_violation in r["violations"] for r in recs)
    assert all(r["raw_output"] is not None and r["predicted_class"] is None for r in recs)


def test_modified_manifest_after_registration_rejected_with_zero_calls(
    bench_world,
    tmp_path,
    monkeypatch,
) -> None:
    world, client = bench_world
    fake_local = tmp_path / "benchmark-local"
    fake_local.mkdir()
    monkeypatch.setitem(settings_mod.MANIFEST_DIRECTORIES, "benchmark-local", fake_local)

    doc = json.loads(
        (settings_mod.DATA_DIR / "synthetic" / builder.SMALL_FILE).read_text(encoding="utf-8")
    )
    target = fake_local / "ubah_uji.json"
    target.write_text(json.dumps(doc), encoding="utf-8")

    manifest_id = _register(client, "ubah_uji.json", directory="benchmark-local")

    # Ubah berkas setelah pendaftaran.
    doc["description"] = "berubah setelah terdaftar"
    target.write_text(json.dumps(doc), encoding="utf-8")

    status, created = _post_run(client, manifest_id, conditions=["P1"], k_values=[5])
    assert status == 201
    assert created["status"] == "DITOLAK"
    assert any(r["code"] == "MANIFEST_BERUBAH" for r in created["rejection_reasons"])

    calls_count = (
        world.session.query(ModelCall).filter(ModelCall.run_id == uuid.UUID(created["id"])).count()
    )
    assert calls_count == 0


def test_invalid_run_config_returns_422(bench_world) -> None:
    _, client = bench_world
    manifest_id = _register(client, builder.SMALL_FILE)
    status, body = _post_run(client, manifest_id, conditions=["P2b"], fewshot_count=None)
    assert status == 422
    assert body["error"]["code"] == "VALIDATION_ERROR"

    status2, _ = _post_run(client, manifest_id, conditions=[])
    assert status2 == 422
