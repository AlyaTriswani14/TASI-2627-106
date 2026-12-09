"""Kinerja pratinjau impor 5.000 baris (T105; SC-003, research R9).

Berkas 5.000 baris dibangun di memori oleh `xlsx_builder.build_rows` dan tidak disimpan ke disk.
Ambang 60 detik berlaku untuk lingkungan demo lokal (quickstart §5), bukan klaim KNF-07.
"""

import time

from tests.conftest import upload_import
from tests.fixtures import xlsx_builder as builder

ROWS = 5_000
LIMIT_SECONDS = 60.0
MAPPING = {
    "no": "A", "owner_name": "B", "nik": "C", "address": "D", "village": "E", "district": "F",
    "business_type": "G", "nib": "H", "capital": "I", "phone": "J", "note": "K",
}


def test_preview_5000_rows_under_60_seconds(import_world, as_user) -> None:
    staff = as_user(import_world.users.staf)
    data = builder.build_rows(ROWS)
    uploaded = upload_import(staff, data, file_name="kinerja.xlsx")
    assert uploaded.status_code == 201, uploaded.text
    batch = uploaded.json()
    assert batch["sheets"][0]["row_count"] == ROWS + 1  # termasuk baris header

    started = time.perf_counter()
    response = staff.put(f"/api/imports/{batch['id']}/preview",
                         json={"sheet_name": "Data", "header_row": 1, "mapping": MAPPING})
    elapsed = time.perf_counter() - started

    assert response.status_code == 200, response.text
    summary = response.json()["summary"]
    assert summary["valid"] + summary["valid_with_findings"] == ROWS
    assert summary["problem"] == 0
    print(f"\nPUT preview {ROWS} baris: {elapsed:.1f} detik")
    assert elapsed < LIMIT_SECONDS, f"PUT preview {ROWS} baris {elapsed:.1f} detik (> 60)"
