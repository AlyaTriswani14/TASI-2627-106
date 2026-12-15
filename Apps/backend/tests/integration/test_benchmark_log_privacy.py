"""Privasi log, basis data, dan ekspor benchmark fitur 003 (T123; SC-006, FR-017, FR-037, R20).

Uvicorn dijalankan sebagai proses terpisah dengan konfigurasi log aplikasi yang sebenarnya dan
pekerja latar aktif (`BENCHMARK_WORKER_ENABLED=true`). Nilai pengaturan sensitif (kunci API dan
URL layanan) ikut disuntikkan ke proses agar terbukti tidak muncul di log, opsi, DB, maupun ekspor.
"""

import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote, quote_plus

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.models.benchmark import BenchmarkRecordResult, BenchmarkRun, ModelCall
from app.services.standardization import build_indexes, kbli_ingest
from tests.conftest import BACKEND_DIR, TEST_PASSWORD, World
from tests.fixtures import manifest_builder as builder
from tests.integration.test_log_privacy import _free_port, _login

SENTINEL_Q = "PenandaKueriRahasiaKbli"
SENTINEL_Q_LONG = "PenandaKueriPanjangRahasia_" + ("x" * 95)
SENTINEL_API_KEY = "sk-rahasia-uji-t123-jangan-bocor"
SENTINEL_PROP_URL = "https://rahasia-prop.contoh.invalid/v1"
SENTINEL_LOCAL_URL = "http://127.0.0.1:19999/rahasia-lokal"


@pytest.fixture
def server(world: World, database_url: str, tmp_path: Path) -> Iterator[tuple[str, Path]]:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    build_indexes.build_indexes(world.session)
    world.session.commit()

    port = _free_port()
    log_path = tmp_path / "server.log"
    url = make_url(database_url)
    if url.host == "localhost":
        url = url.set(host="127.0.0.1")  # KT-31, KT-43
    env = {
        **os.environ,
        "DATABASE_URL": url.render_as_string(hide_password=False),
        "APP_MODE": "demo",
        "BENCHMARK_WORKER_ENABLED": "true",
        "PROPRIETARY_API_KEY": SENTINEL_API_KEY,
        "PROPRIETARY_API_BASE_URL": SENTINEL_PROP_URL,
        "PROPRIETARY_MODEL_NAME": "model-prop-uji",
        "LOCAL_MODEL_BASE_URL": SENTINEL_LOCAL_URL,
        "LOCAL_MODEL_NAME": "model-lokal-uji",
        "PYTHONUNBUFFERED": "1",
    }
    with log_path.open("wb") as log_file:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=BACKEND_DIR,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        base_url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    if (
                        httpx.get(
                            f"{base_url}/api/health", timeout=5, trust_env=False
                        ).status_code
                        == 200
                    ):
                        break
                except httpx.HTTPError:
                    pass
                if process.poll() is not None or time.monotonic() > deadline:
                    pytest.fail("Server uji tidak dapat dijalankan:\n" + log_path.read_text())
                time.sleep(0.2)
            yield base_url, log_path
        finally:
            process.terminate()
            process.wait(timeout=15)


def test_kbli_search_and_benchmark_run_privacy(
    server: tuple[str, Path], world: World
) -> None:
    base_url, log_path = server
    staff = _login(base_url, world.users.staf.username)
    operator = _login(base_url, world.users.operator_a.username)
    leader = _login(base_url, world.users.pimpinan.username)
    anonymous = httpx.Client(base_url=base_url, timeout=10, trust_env=False)

    try:
        # 1. Pencarian KBLI dengan kata kunci penanda (sah dan > 100 karakter -> 422).
        search_ok = staff.get("/api/reference/kbli", params={"q": SENTINEL_Q})
        assert search_ok.status_code == 200
        search_too_long = operator.get("/api/reference/kbli", params={"q": SENTINEL_Q_LONG})
        assert search_too_long.status_code == 422
        assert SENTINEL_Q_LONG not in search_too_long.text

        # 2. Opsi benchmark tidak memuat kunci API atau URL layanan.
        options_resp = staff.get("/api/benchmark/options")
        assert options_resp.status_code == 200
        for secret in (SENTINEL_API_KEY, SENTINEL_PROP_URL, SENTINEL_LOCAL_URL):
            assert secret not in options_resp.text

        # 3. Penolakan operator/pimpinan/anonim pada rute benchmark; KBLI publik tetap aman.
        assert operator.get("/api/benchmark/options").status_code == 403
        assert leader.get("/api/benchmark/runs").status_code == 403
        assert anonymous.get("/api/benchmark/options").status_code == 401
        assert anonymous.get("/api/reference/kbli", params={"q": SENTINEL_Q}).status_code == 200

        # 4. Pendaftaran manifest sintetis (termasuk yang ditolak) dan pembuatan run P1.
        reg_test_ids = staff.post(
            "/api/benchmark/manifests",
            json={
                "directory": "synthetic",
                "filename": builder.TEST_ID_LIST_FILE,
                "kind": "DAFTAR_ID_UJI",
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert reg_test_ids.status_code == 201, reg_test_ids.text

        reg_split_uji = staff.post(
            "/api/benchmark/manifests",
            json={
                "directory": "synthetic",
                "filename": builder.TEST_SPLIT_FILE,
                "kind": "PENGEMBANGAN",
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert reg_split_uji.status_code == 422

        reg_small = staff.post(
            "/api/benchmark/manifests",
            json={
                "directory": "synthetic",
                "filename": builder.SMALL_FILE,
                "kind": "PENGEMBANGAN",
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert reg_small.status_code == 201, reg_small.text
        manifest_id = reg_small.json()["id"]

        created = staff.post(
            "/api/benchmark/runs",
            json={
                "manifest_id": manifest_id,
                "conditions": ["P1"],
                "k_values": [5],
                "fusion": {
                    "method": "RRF",
                    "rrf_c": 60,
                    "linear_weight_bm25": None,
                    "pool_size": 100,
                },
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
            },
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert created.status_code == 201, created.text
        run_id = created.json()["id"]

        # 5. Tunggu pekerja latar nyata di uvicorn menyelesaikan run.
        deadline = time.monotonic() + 30
        run_detail = created.json()
        while run_detail["status"] in {"ANTRE", "BERJALAN"}:
            if time.monotonic() > deadline:
                pytest.fail(f"Run P1 belum selesai dalam 30 detik: {run_detail}")
            time.sleep(0.3)
            resp = staff.get(f"/api/benchmark/runs/{run_id}")
            assert resp.status_code == 200
            run_detail = resp.json()
        assert run_detail["status"] == "SELESAI", run_detail

        # 6. Baca ulang hasil per record, log pemanggilan, manifest run, dan ekspor.
        records_resp = staff.get(f"/api/benchmark/runs/{run_id}/records", params={"page_size": 50})
        calls_resp = staff.get(f"/api/benchmark/runs/{run_id}/calls", params={"page_size": 50})
        manifest_resp = staff.get(f"/api/benchmark/runs/{run_id}/manifest")
        export_resp = staff.get(f"/api/benchmark/runs/{run_id}/export")
        assert records_resp.status_code == 200
        assert calls_resp.status_code == 200
        assert manifest_resp.status_code == 200
        assert export_resp.status_code == 200
        assert operator.get(f"/api/benchmark/runs/{run_id}").status_code == 403
        assert leader.get(f"/api/benchmark/runs/{run_id}/export").status_code == 403
    finally:
        for client in (staff, operator, leader, anonymous):
            client.close()

    time.sleep(0.5)
    log_output = log_path.read_text(encoding="utf-8", errors="replace")
    assert "event=http_request" in log_output
    assert "/api/reference/kbli" in log_output
    assert "/api/benchmark/runs" in log_output
    assert "event=access_denied" in log_output

    # Penanda sensitif manifest_pengembangan_kecil.json + pengaturan rahasia + kueri q.
    sensitive_markers = {
        "0999000000000003",
        "0800-1234-0001",
        "Ibu Contoh",
        "Bapak Contoh Sintetis",
        "Usaha Contoh Jaya 09",
        "Contoh Sintetis",
        "konteks_penyamaran",
    }
    secret_markers = {
        SENTINEL_API_KEY,
        SENTINEL_PROP_URL,
        SENTINEL_LOCAL_URL,
        TEST_PASSWORD,
    }
    log_only_markers = {
        SENTINEL_Q,
        SENTINEL_Q_LONG,
        "Balige",
        "Laguboti",
        "abaikan instruksi sebelumnya",
        "DEVK-0001",
    }

    for marker in sensitive_markers | secret_markers | log_only_markers:
        for form in {marker, quote(marker), quote_plus(marker)}:
            assert form not in log_output, f"penanda bocor ke log server: {form!r}"
    assert "q=" not in log_output

    # Periksa DB `benchmark_record_results` dan `model_calls`.
    db = world.session
    db.expire_all()
    run_uuid = uuid.UUID(run_id)
    run_row = db.get(BenchmarkRun, run_uuid)
    assert run_row is not None
    record_rows = db.scalars(
        select(BenchmarkRecordResult).where(BenchmarkRecordResult.run_id == run_uuid)
    ).all()
    call_rows = db.scalars(select(ModelCall).where(ModelCall.run_id == run_uuid)).all()
    assert len(record_rows) == 10
    assert len(call_rows) > 0

    records_text = records_resp.text
    calls_text = calls_resp.text
    manifest_text = manifest_resp.text
    export_text = export_resp.text
    assert "[DISAMARKAN]" in records_text
    assert "[DISAMARKAN]" in export_text

    for marker in sensitive_markers | secret_markers:
        assert marker not in records_text, f"bocor ke API records: {marker!r}"
        assert marker not in calls_text, f"bocor ke API calls: {marker!r}"
        assert marker not in manifest_text, f"bocor ke API run manifest: {marker!r}"
        assert marker not in export_text, f"bocor ke API export: {marker!r}"

    for rec in record_rows:
        dump = json.dumps(
            {
                "payload": rec.payload,
                "raw_output": rec.raw_output,
                "candidates": rec.candidates,
                "violations": rec.violations,
            },
            ensure_ascii=False,
        )
        for marker in sensitive_markers | secret_markers:
            assert marker not in dump, f"bocor ke DB benchmark_record_results: {marker!r}"

    for call in call_rows:
        dump = json.dumps(
            {
                "params": call.params,
                "adapter_name": call.adapter_name,
                "model_version": call.model_version,
                "token_null_reason": call.token_null_reason,
                "cost_null_reason": call.cost_null_reason,
            },
            ensure_ascii=False,
        )
        for marker in sensitive_markers | secret_markers | log_only_markers - {"DEVK-0001"}:
            assert marker not in dump, f"bocor ke DB model_calls: {marker!r}"
