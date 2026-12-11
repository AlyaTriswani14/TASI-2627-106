"""Matriks akses seluruh rute `/api/benchmark/**` (fitur 003 T097; FR-040, kontrak §4, SC-013)."""

import uuid

import pytest

from app import db as app_db
from app.services.standardization import build_indexes, kbli_ingest, runner
from tests.conftest import World, access_denied_lines
from tests.fixtures import manifest_builder as builder

DENIED_ROLES = ("operator_a", "operator_b", "operator_tanpa_desa", "pimpinan")


def _routes(manifest_id: str, run_id: str) -> list[tuple[str, str, dict]]:
    return [
        ("GET", "/api/benchmark/options", {}),
        ("GET", "/api/benchmark/manifests/available", {}),
        ("GET", "/api/benchmark/manifests", {}),
        (
            "POST",
            "/api/benchmark/manifests",
            {
                "json": {
                    "directory": "synthetic",
                    "filename": builder.SMALL_FILE,
                    "kind": "PENGEMBANGAN",
                },
                "headers": {"Idempotency-Key": str(uuid.uuid4())},
            },
        ),
        ("GET", "/api/benchmark/runs", {}),
        (
            "POST",
            "/api/benchmark/runs",
            {
                "json": {
                    "manifest_id": manifest_id,
                    "conditions": ["B0"],
                    "k_values": [5],
                    "fusion": {
                        "method": "RRF",
                        "rrf_c": 60,
                        "linear_weight_bm25": None,
                        "pool_size": 100,
                    },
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
                "headers": {"Idempotency-Key": str(uuid.uuid4())},
            },
        ),
        ("GET", f"/api/benchmark/runs/{run_id}", {}),
        ("GET", f"/api/benchmark/runs/{run_id}/records", {}),
        ("GET", f"/api/benchmark/runs/{run_id}/calls", {}),
        ("GET", f"/api/benchmark/runs/{run_id}/manifest", {}),
        ("GET", f"/api/benchmark/runs/{run_id}/export", {}),
    ]


@pytest.fixture
def seeded_run(world: World, as_user):
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()

    staff = as_user(world.users.staf)
    m_resp = staff.post(
        "/api/benchmark/manifests",
        json={"directory": "synthetic", "filename": builder.SMALL_FILE, "kind": "PENGEMBANGAN"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert m_resp.status_code == 201
    manifest_id = m_resp.json()["id"]

    r_resp = staff.post(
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
    assert r_resp.status_code == 201
    run_id = r_resp.json()["id"]
    runner.process_next_run(app_db.new_session)
    return world, manifest_id, run_id


def test_without_session_401_everywhere(seeded_run, as_user) -> None:
    _, manifest_id, run_id = seeded_run
    anon = as_user(None)
    for method, path, kwargs in _routes(manifest_id, run_id):
        resp = anon.request(method, path, **kwargs)
        assert resp.status_code == 401, (method, path)
        assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("role", DENIED_ROLES)
def test_non_staff_denied_403_identically_for_existing_and_random_run(
    role: str,
    seeded_run,
    as_user,
    app_caplog,
) -> None:
    world, manifest_id, run_id = seeded_run
    client = as_user(getattr(world.users, role))
    guessed = str(uuid.uuid4())
    for existing, missing in zip(
        _routes(manifest_id, run_id), _routes(manifest_id, guessed), strict=True
    ):
        m1, p1, k1 = existing
        m2, p2, k2 = missing
        real = client.request(m1, p1, **k1)
        fake = client.request(m2, p2, **k2)
        assert real.status_code == 403, (role, m1, p1, real.text)
        assert fake.status_code == 403, (role, m2, p2)
        assert real.json() == fake.json()
        assert real.json()["error"]["code"] == "ACCESS_DENIED"
        assert run_id not in real.text
    lines = access_denied_lines(app_caplog)
    assert len(lines) == 2 * len(_routes(manifest_id, run_id))


def test_staff_allowed_everywhere_and_404_run_not_found_only_for_staff(seeded_run, as_user) -> None:
    world, manifest_id, run_id = seeded_run
    staff = as_user(world.users.staf)

    assert staff.get("/api/benchmark/options").status_code == 200
    assert staff.get("/api/benchmark/manifests/available").status_code == 200
    assert staff.get("/api/benchmark/manifests").status_code == 200
    assert staff.get("/api/benchmark/runs").status_code == 200
    assert staff.get(f"/api/benchmark/runs/{run_id}").status_code == 200
    assert staff.get(f"/api/benchmark/runs/{run_id}/records").status_code == 200
    assert staff.get(f"/api/benchmark/runs/{run_id}/calls").status_code == 200
    assert staff.get(f"/api/benchmark/runs/{run_id}/manifest").status_code == 200
    assert staff.get(f"/api/benchmark/runs/{run_id}/export").status_code == 200

    guessed = str(uuid.uuid4())
    for suffix in ("", "/records", "/calls", "/manifest", "/export"):
        resp = staff.get(f"/api/benchmark/runs/{guessed}{suffix}")
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "RUN_NOT_FOUND"
