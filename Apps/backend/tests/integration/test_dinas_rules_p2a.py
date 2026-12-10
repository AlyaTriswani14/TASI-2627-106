"""Uji integrasi aturan dinas dan glosarium P2a (fitur 003 T098; US6 #1–#3, FR-038–FR-039)."""

import uuid

import pytest

from app import db as app_db
from app.services.standardization import build_indexes, kbli_ingest, runner
from tests.conftest import World
from tests.fixtures import manifest_builder as builder


@pytest.fixture
def staff_setup(world: World, as_user):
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
    return client, reg.json()["id"]


def _post_p2a(client, manifest_id: str, glossary: dict, *, conditions=None) -> dict:
    resp = client.post(
        "/api/benchmark/runs",
        json={
            "manifest_id": manifest_id,
            "conditions": conditions or ["P2a"],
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
            "glossary": glossary,
            "timeout_seconds": 60,
            "max_retries": 2,
        },
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_options_dinas_rules_waiting_and_glossary_fixtures_empty_outside_dev(
    staff_setup,
    monkeypatch,
) -> None:
    client, manifest_id = staff_setup
    opts = client.get("/api/benchmark/options").json()
    assert len(opts["dinas_rules"]) == 3
    assert all(r["status"] == "MENUNGGU_DOKUMEN_DINAS" for r in opts["dinas_rules"])
    assert opts["glossary_fixtures"] == []  # mode demo

    # P2a dengan glosarium AKTIF ditolak.
    r1 = _post_p2a(client, manifest_id, {"source": "AKTIF"})
    assert r1["status"] == "DITOLAK"
    assert [r["code"] for r in r1["rejection_reasons"]] == ["GLOSARIUM_MENUNGGU_DOKUMEN_DINAS"]

    # FIXTURE di luar development ditolak.
    r2 = _post_p2a(
        client, manifest_id, {"source": "FIXTURE", "fixture_file": builder.GLOSSARY_FILE}
    )
    assert r2["status"] == "DITOLAK"
    assert [r["code"] for r in r2["rejection_reasons"]] == ["FIXTURE_GLOSARIUM_BUKAN_DEVELOPMENT"]


def test_glossary_fixture_in_development_mode_only_used_for_p2a(
    staff_setup,
    monkeypatch,
) -> None:
    client, manifest_id = staff_setup
    monkeypatch.setenv("APP_MODE", "development")
    from app.settings import get_settings

    get_settings.cache_clear()
    try:
        opts = client.get("/api/benchmark/options").json()
        assert opts["mode"] == "development"
        assert len(opts["glossary_fixtures"]) == 1
        assert opts["glossary_fixtures"][0]["file"] == builder.GLOSSARY_FILE

        r = _post_p2a(
            client,
            manifest_id,
            {"source": "FIXTURE", "fixture_file": builder.GLOSSARY_FILE},
            conditions=["P1", "P2a"],
        )
        assert r["status"] == "ANTRE"
        assert r["is_simulated"] is True
        runner.process_next_run(app_db.new_session)
        detail = client.get(f"/api/benchmark/runs/{r['id']}").json()
        assert detail["status"] == "SELESAI"

        manifest_doc = client.get(f"/api/benchmark/runs/{r['id']}/manifest").json()
        assert manifest_doc["glossary"]["source"] == "FIXTURE"
        assert manifest_doc["glossary"]["label"] == "uji perangkat lunak"
    finally:
        monkeypatch.delenv("APP_MODE", raising=False)
        get_settings.cache_clear()
