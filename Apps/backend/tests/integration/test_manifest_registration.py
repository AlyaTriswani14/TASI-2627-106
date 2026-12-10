"""Uji integrasi pendaftaran manifest benchmark (fitur 003 T087; kontrak §3.2, SC-008)."""

import json
import uuid

import pytest
from sqlalchemy import func, select

from app import settings as settings_mod
from app.models.benchmark import DevManifest
from app.services.standardization import kbli_ingest
from tests.conftest import World
from tests.fixtures import manifest_builder as builder


@pytest.fixture
def staff_client(world: World, as_user, tmp_path, monkeypatch):
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    # Direktori benchmark-local diuji dengan direktori sementara, bukan folder nyata.
    fake_local = tmp_path / "benchmark-local"
    fake_local.mkdir()
    (fake_local / "catatan.txt").write_text("bukan json", encoding="utf-8")
    (fake_local / "sub").mkdir()
    (fake_local / "sub" / "nested.json").write_text("{}", encoding="utf-8")
    monkeypatch.setitem(settings_mod.MANIFEST_DIRECTORIES, "benchmark-local", fake_local)
    return as_user(world.users.staf), fake_local


def _reg(
    client,
    filename: str,
    *,
    kind: str = "PENGEMBANGAN",
    directory: str = "synthetic",
    key: str | None = None,
):
    headers = {}
    if key != "":
        headers["Idempotency-Key"] = key or str(uuid.uuid4())
    return client.post(
        "/api/benchmark/manifests",
        json={"directory": directory, "filename": filename, "kind": kind},
        headers=headers,
    )


def test_available_lists_only_json_files_in_allowed_dirs(staff_client) -> None:
    client, fake_local = staff_client
    (fake_local / "lokal_uji.json").write_text(
        json.dumps({"format": "daftar-id-uji-v1", "dataset_label": "RESMI", "record_ids": ["X-1"]}),
        encoding="utf-8",
    )
    resp = client.get("/api/benchmark/manifests/available")
    assert resp.status_code == 200
    items = resp.json()["items"]
    names = {(i["directory"], i["filename"]) for i in items}
    assert ("synthetic", builder.DEV_FILE) in names
    assert ("benchmark-local", "lokal_uji.json") in names
    assert ("benchmark-local", "catatan.txt") not in names
    assert all(i["filename"].endswith(".json") for i in items)


def test_register_test_id_list_then_dev_manifest_and_idempotency(
    staff_client, world: World
) -> None:
    client, _ = staff_client
    # Idempotency-Key wajib.
    assert _reg(client, builder.TEST_ID_LIST_FILE, kind="DAFTAR_ID_UJI", key="").status_code == 422

    r1 = _reg(client, builder.TEST_ID_LIST_FILE, kind="DAFTAR_ID_UJI")
    assert r1.status_code == 201, r1.text
    b1 = r1.json()
    assert b1["kind"] == "DAFTAR_ID_UJI"
    assert b1["dataset_label"] == "SINTETIS"
    assert b1["labels_available"] is None
    assert b1["record_count"] == 400
    assert b1["is_active"] is True

    key = str(uuid.uuid4())
    r2 = _reg(client, builder.DEV_FILE, kind="PENGEMBANGAN", key=key)
    assert r2.status_code == 201, r2.text
    b2 = r2.json()
    assert b2["dataset_label"] == "SINTETIS"
    assert b2["labels_available"] is True
    assert b2["record_count"] == 100
    assert len(b2["sha256"]) == 64
    assert b2["warnings"] == []

    # Kunci idempotensi sama + isi sama mengembalikan objek sama.
    r2_dup = _reg(client, builder.DEV_FILE, kind="PENGEMBANGAN", key=key)
    assert r2_dup.status_code == 201
    assert r2_dup.json()["id"] == b2["id"]

    # Daftar terdaftar tidak memuat isi record.
    listing = client.get("/api/benchmark/manifests")
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 2
    assert "records" not in listing.text

    # Mendaftarkan berkas yang sama dengan kunci berbeda -> SUDAH_TERDAFTAR.
    again = _reg(client, builder.DEV_FILE, kind="PENGEMBANGAN")
    assert again.status_code == 422
    assert again.json()["error"]["code"] == "MANIFEST_REJECTED"
    assert again.json()["error"]["violations"][0]["code"] == "SUDAH_TERDAFTAR"


def test_rejected_manifests_save_nothing_and_report_offending_ids(
    staff_client, world: World
) -> None:
    client, _ = staff_client
    assert _reg(client, builder.TEST_ID_LIST_FILE, kind="DAFTAR_ID_UJI").status_code == 201
    before_count = world.session.scalar(select(func.count()).select_from(DevManifest))

    cases = [
        (builder.WITH_TEST_ID_FILE, "ID_UJI_TERKUNCI", builder.OVERLAP_TEST_ID),
        (builder.TEST_SPLIT_FILE, "SPLIT_BUKAN_PENGEMBANGAN", "DEVS-0003"),
        (builder.DUPLICATE_ID_FILE, "ID_GANDA", "DEVG-0001"),
    ]
    for filename, expected_code, expected_id in cases:
        resp = _reg(client, filename)
        assert resp.status_code == 422, (filename, resp.text)
        err = resp.json()["error"]
        assert err["code"] == "MANIFEST_REJECTED"
        viol = next(v for v in err["violations"] if v["code"] == expected_code)
        assert expected_id in viol["record_ids"]

    after_count = world.session.scalar(select(func.count()).select_from(DevManifest))
    assert after_count == before_count


def test_missing_and_invalid_filename_rejected(staff_client) -> None:
    client, _ = staff_client
    missing = _reg(client, "tidak_ada_sama_sekali.json")
    assert missing.status_code == 422
    assert missing.json()["error"]["violations"][0]["code"] == "BERKAS_TIDAK_ADA"

    bad = _reg(client, "../rahasia.json")
    assert bad.status_code == 422
    assert bad.json()["error"]["violations"][0]["code"] == "NAMA_BERKAS_TIDAK_SAH"


def test_new_test_id_list_deactivates_previous_and_warns_when_absent(
    staff_client, world: World
) -> None:
    client, fake_local = staff_client

    # Tanpa daftar ID uji aktif di mode demo: tetap 201 dengan peringatan DAFTAR_ID_UJI_BELUM_ADA.
    r_warn = _reg(client, builder.DEV_FILE)
    assert r_warn.status_code == 201, r_warn.text
    assert "DAFTAR_ID_UJI_BELUM_ADA" in r_warn.json()["warnings"]

    # Daftar ID uji pertama.
    r_list1 = _reg(client, builder.TEST_ID_LIST_FILE, kind="DAFTAR_ID_UJI")
    assert r_list1.status_code == 201
    id1 = uuid.UUID(r_list1.json()["id"])

    # Setelah ada daftar aktif, manifest berisi ID uji ditolak ID_UJI_TERKUNCI.
    r_overlap = _reg(client, builder.WITH_TEST_ID_FILE)
    assert r_overlap.status_code == 422
    assert r_overlap.json()["error"]["violations"][0]["code"] == "ID_UJI_TERKUNCI"

    # Daftar ID uji kedua menonaktifkan yang pertama.
    (fake_local / "daftar_baru.json").write_text(
        json.dumps(
            {"format": "daftar-id-uji-v1", "dataset_label": "RESMI", "record_ids": ["RES-001"]}
        ),
        encoding="utf-8",
    )
    r_list2 = _reg(client, "daftar_baru.json", kind="DAFTAR_ID_UJI", directory="benchmark-local")
    assert r_list2.status_code == 201
    id2 = uuid.UUID(r_list2.json()["id"])

    world.session.expire_all()
    assert world.session.get(DevManifest, id1).is_active is False
    assert world.session.get(DevManifest, id2).is_active is True
