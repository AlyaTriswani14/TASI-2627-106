"""Privasi log dan audit pada alur impor (T104; SC-011, research R20, contracts 002 §1).

Seperti `test_log_privacy.py` (fitur 001), uvicorn dijalankan sebagai proses terpisah dengan
konfigurasi log aplikasi yang sebenarnya; stdout dan stderr ditangkap ke berkas. Berkas uji adalah
fixture campuran sintetis yang diberi nama berkas, nama sheet, dan isi header penanda. Seluruh jalur
impor, impor ulang, pembatalan, unduh sumber, nilai sumber usaha, dan penandaan pasangan duplikat
dilalui, termasuk penolakan berkas dan penolakan akses. Setelah itu:

- tidak satu pun penanda (NIK `0999…`, "Pengusaha Contoh", nama berkas, nama sheet, isi header)
  muncul di keluaran proses, dalam bentuk asli maupun terkode URL;
- `audit_events.changes` kejadian impor hanya memuat hitungan, dan kejadian penandaan pasangan hanya
  memuat status lama/baru.
"""

import io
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
from openpyxl import load_workbook
from sqlalchemy import or_, select
from sqlalchemy.engine import make_url

from app.models.audit import IMPORT_ACTIONS, AuditEvent
from app.services.audit import BATCH_COUNT_FIELDS
from tests.conftest import BACKEND_DIR, VILLAGE_A, World
from tests.fixtures import xlsx_builder as builder
from tests.integration.test_log_privacy import _free_port, _login

SENTINEL_FILE = "Berkas Penanda Rahasia.xlsx"
SENTINEL_SHEET = "SheetPenandaRahasia"
SENTINEL_HEADER = "Kolom Penanda Rahasia"
SENTINEL_CELL = "catatan internal sintetis"
_, KEY = builder.build_mixed()


def _sentinel_workbook() -> bytes:
    """Fixture campuran dengan sheet dan header kolom L penanda (rumus kehilangan nilai tersimpan
    saat disimpan ulang; baris itu menjadi bermasalah dan dikecualikan)."""
    mixed, _ = builder.build_mixed()
    wb = load_workbook(io.BytesIO(mixed))
    ws = wb["Data"]
    ws.title = SENTINEL_SHEET
    ws[f"L{KEY['header_row']}"] = SENTINEL_HEADER
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _fixture_niks() -> set[str]:
    niks = set()
    for spec in builder._mixed_specs():
        if spec is None:
            continue
        nik = spec.cells.get("C")
        if nik is not None:
            niks.add(str(nik))
    return niks


@pytest.fixture
def server(import_world: World, database_url: str, tmp_path: Path) -> Iterator[tuple[str, Path]]:
    port = _free_port()
    log_path = tmp_path / "server.log"
    url = make_url(database_url)
    if url.host == "localhost":
        url = url.set(host="127.0.0.1")  # KT-31, KT-43
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False),
           "APP_MODE": "demo", "PYTHONUNBUFFERED": "1"}
    with log_path.open("wb") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
             "--port", str(port)],
            cwd=BACKEND_DIR, env=env, stdout=log_file, stderr=subprocess.STDOUT,
        )
        base_url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    if httpx.get(f"{base_url}/api/health", timeout=5,
                                 trust_env=False).status_code == 200:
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


def _upload(client: httpx.Client, data: bytes) -> httpx.Response:
    return client.post(
        "/api/imports",
        content=data,
        headers={"Content-Type": "application/octet-stream",
                 "X-Nama-Berkas": quote(SENTINEL_FILE),
                 "Idempotency-Key": str(uuid.uuid4())},
    )


def _preview_body(**extra) -> dict:
    return {"sheet_name": SENTINEL_SHEET, "header_row": KEY["header_row"],
            "mapping": KEY["mapping"], **extra}


def _run_full_flow(staff: httpx.Client, operator: httpx.Client, data: bytes) -> str:
    """Unggah → header → pratinjau → koreksi → konfirmasi; mengembalikan id batch."""
    batch = _upload(staff, data)
    assert batch.status_code == 201, batch.text
    batch_id = batch.json()["id"]
    assert staff.post(f"/api/imports/{batch_id}/header",
                      json={"sheet_name": SENTINEL_SHEET,
                            "header_row": KEY["header_row"]}).status_code == 200
    # Pratinjau ditolak validasi (desa tidak dipetakan), lalu pratinjau sah.
    no_village = {k: v for k, v in KEY["mapping"].items() if k != "village"}
    assert staff.put(f"/api/imports/{batch_id}/preview",
                     json=_preview_body(mapping=no_village)).status_code == 422
    assert staff.put(f"/api/imports/{batch_id}/preview",
                     json=_preview_body()).status_code == 200
    assert staff.get(f"/api/imports/{batch_id}/preview").status_code == 200

    rows = f"/api/imports/{batch_id}/rows"
    assert staff.get(rows, params={"page_size": 100}).status_code == 200
    staff.patch(f"{rows}/6", json={"action": "PILIH_DESA", "village_code": VILLAGE_A,
                                   "apply_to_same_source": True})
    staff.patch(f"{rows}/7", json={"action": "ISI_MODAL", "capital_idr": 3_000_000})
    for number, body in {
        14: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "USAHA_BERBEDA_MENURUT_SUMBER"},
        15: {"action": "DUPLIKAT_KECUALIKAN"},
        18: {"action": "DUPLIKAT_IMPOR_TERPISAH", "reason": "PERLU_PENINJAUAN_STAF"},
    }.items():
        assert staff.patch(f"{rows}/{number}", json=body).status_code == 200, number

    # Konfirmasi ditolak selama masih ada baris bermasalah.
    early = staff.post(f"/api/imports/{batch_id}/commit", json={},
                       headers={"Idempotency-Key": str(uuid.uuid4())})
    assert early.status_code == 409
    problems = staff.get(rows, params={"status": "BERMASALAH", "page_size": 100}).json()["items"]
    for row in problems:
        assert staff.patch(f"{rows}/{row['row_number']}",
                           json={"action": "KECUALIKAN"}).status_code == 200

    # Operator menebak batch: 403 tanpa isi.
    assert operator.get(f"/api/imports/{batch_id}").status_code == 403
    assert operator.get(rows).status_code == 403

    committed = staff.post(f"/api/imports/{batch_id}/commit", json={},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    assert committed.status_code == 200, committed.text
    assert staff.get(f"/api/imports/{batch_id}/source-file").status_code == 200
    return batch_id


def test_import_flow_logs_and_audit_contain_no_identity(
    server: tuple[str, Path], import_world: World
) -> None:
    base_url, log_path = server
    data = _sentinel_workbook()
    staff = _login(base_url, import_world.users.staf.username)
    operator = _login(base_url, import_world.users.operator_a.username)
    leader = _login(base_url, import_world.users.pimpinan.username)

    # Berkas ditolak (nama berkas penanda tetap tidak boleh tercatat).
    rejected = _upload(staff, builder.build_rejects()["bukan_zip"][0])
    assert rejected.status_code == 422
    assert SENTINEL_FILE not in rejected.text
    assert _upload(operator, data).status_code == 403

    batch_id = _run_full_flow(staff, operator, data)

    # Usaha hasil impor: daftar, detail, nilai sumber; operator detail tanpa nilai sumber.
    imported = staff.get("/api/businesses", params={"data_origin": "IMPOR",
                                                    "page_size": 100}).json()["items"]
    assert imported
    business_id = imported[0]["id"]
    assert staff.get(f"/api/businesses/{business_id}").status_code == 200
    assert staff.get(f"/api/businesses/{business_id}/import-source").status_code == 200
    assert operator.get(f"/api/businesses/{business_id}/import-source").status_code == 403
    assert leader.get(f"/api/businesses/{business_id}").status_code == 403

    # Impor ulang: peringatan, lalu dilanjutkan dengan alasan, lalu dibatalkan.
    again = _upload(staff, data).json()["id"]
    warned = staff.put(f"/api/imports/{again}/preview", json=_preview_body())
    assert warned.status_code == 409
    assert warned.json()["error"]["code"] == "REIMPORT_CONFIRMATION_REQUIRED"
    assert SENTINEL_FILE not in warned.text and SENTINEL_SHEET not in warned.text
    acked = staff.put(f"/api/imports/{again}/preview",
                      json=_preview_body(reimport_ack={"reason": "DIMINTA_DINAS"}))
    assert acked.status_code == 200, acked.text
    assert staff.delete(f"/api/imports/{again}").status_code == 204
    assert staff.get(f"/api/imports/{again}/source-file").status_code == 404

    # Penandaan pasangan duplikat.
    pairs = staff.get("/api/duplicate-pairs", params={"source": "IMPOR"}).json()["items"]
    assert pairs
    pair_id = pairs[0]["id"]
    assert staff.get(f"/api/duplicate-pairs/{pair_id}").status_code == 200
    marked = staff.post(
        f"/api/duplicate-pairs/{pair_id}/markings",
        json={"status": "USAHA_BERBEDA", "reason": "PEMILIK_ATAU_JENIS_BERBEDA",
              "expected_version": 0},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert marked.status_code == 200, marked.text
    assert operator.get("/api/duplicate-pairs").status_code == 403
    assert staff.get("/api/imports").status_code == 200
    for client in (staff, operator, leader):
        client.close()

    time.sleep(0.5)  # beri waktu baris terakhir ditulis
    output = log_path.read_text(encoding="utf-8", errors="replace")
    # Log memang tertulis oleh proses (uji tidak kosong).
    assert "event=http_request" in output and "/api/imports" in output
    assert "event=access_denied" in output

    markers = {SENTINEL_FILE, SENTINEL_SHEET, SENTINEL_HEADER, SENTINEL_CELL, "Penanda",
               "Pengusaha Contoh", "PENGUSAHA CONTOH", "NAMA PENGUSAHA", "Modal Usaha (Rp)",
               "No Telp", "Jalan Contoh", *_fixture_niks()}
    for marker in markers:
        for form in {marker, quote(marker), quote_plus(marker)}:
            assert form not in output, f"penanda bocor ke log: {form!r}"

    # Audit kejadian batch hanya hitungan; penandaan pasangan hanya status lama/baru.
    db = import_world.session
    db.expire_all()
    events = db.scalars(
        select(AuditEvent).where(
            or_(AuditEvent.action.in_(IMPORT_ACTIONS),
                AuditEvent.action == "DUPLICATE_PAIR_MARKED")
        )
    ).all()
    actions = {e.action for e in events}
    assert {"IMPORT_UPLOADED", "IMPORT_COMMITTED", "IMPORT_REIMPORT_CONTINUED",
            "IMPORT_CANCELLED", "DUPLICATE_PAIR_MARKED"} <= actions
    statuses = {"BELUM_DITINJAU", "USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"}
    for event in events:
        serialized = json.dumps(event.changes, ensure_ascii=False)
        for marker in markers:
            assert marker not in serialized, (event.action, marker)
        if event.action in IMPORT_ACTIONS:
            assert event.import_batch_id is not None
            for entry in event.changes:
                assert set(entry) == {"field", "count"}
                assert entry["field"] in BATCH_COUNT_FIELDS
                assert isinstance(entry["count"], int) and not isinstance(entry["count"], bool)
        else:
            assert event.changes == [
                {"field": "staff_status", "old": "BELUM_DITINJAU", "new": "USAHA_BERBEDA"}
            ]
            assert {event.changes[0]["old"], event.changes[0]["new"]} <= statuses
    assert any(str(e.import_batch_id) == batch_id for e in events)
