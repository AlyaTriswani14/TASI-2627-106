"""Ingest referensi wilayah Kemendagri ke basis data (KT-188; `app.services.wilayah_ingest`)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.wilayah import District, ReferenceVersion, Village
from app.services import wilayah_ingest as wi
from tests.conftest import World

HEADER = "kode_kecamatan,nama_kecamatan,kode_desa,nama_desa,jenis\n"


def _wilayah_versions(session: Session) -> list[ReferenceVersion]:
    return list(session.scalars(
        select(ReferenceVersion).where(ReferenceVersion.kind == "WILAYAH")
        .order_by(ReferenceVersion.loaded_at)
    ))


def test_official_file_loaded_once_and_idempotent(db_session: Session) -> None:
    first = wi.ingest_file(db_session, wi.OFFICIAL_FILE)
    db_session.commit()
    assert first.status == "DIMUAT"
    assert first.entry_counts == {"KECAMATAN": 16, "DESA": 231, "KELURAHAN": 13}
    (version,) = _wilayah_versions(db_session)
    assert version.is_active and not version.is_example
    assert version.publication == wi.PUBLICATION
    assert version.source_sha256 and len(version.source_sha256) == 64
    assert db_session.scalar(select(func.count()).select_from(District)) == 16
    assert db_session.scalar(select(func.count()).select_from(Village)) == 244

    second = wi.ingest_file(db_session, wi.OFFICIAL_FILE)
    db_session.commit()
    assert (second.status, second.version_id) == ("SUDAH_DIMUAT", first.version_id)
    assert len(_wilayah_versions(db_session)) == 1


def test_rejected_file_writes_nothing(db_session: Session) -> None:
    bad = (HEADER + "12.12.01,Balige,12.12.01.2003,Hutanamora,Desa\n"
           "12.12.01,Balige,12.12.01.209,X,Desa\n").encode()
    with pytest.raises(wi.WilayahIngestRejected) as info:
        wi.ingest_bytes(db_session, bad, "rusak.csv")
    assert [v.reason for v in info.value.violations] == ["KODE_DESA_TIDAK_SAH"]
    db_session.rollback()
    assert _wilayah_versions(db_session) == []
    assert db_session.scalar(select(func.count()).select_from(Village)) == 0


def test_missing_file_reported(db_session: Session, tmp_path) -> None:
    with pytest.raises(wi.WilayahIngestError, match="tidak ditemukan"):
        wi.ingest_file(db_session, tmp_path / "tidak-ada.csv")


def test_new_version_replaces_active_and_hides_dropped_codes(
    world: World, as_user
) -> None:
    """Versi lama dinonaktifkan; kode yang sama pindah versi, kode yang hilang tidak tampil lagi."""
    session = world.session
    new_file = (HEADER + "12.12.01,Balige,12.12.01.2003,Hutanamora Baru,Desa\n").encode()
    result = wi.ingest_bytes(session, new_file, "wilayah_baru.csv")
    session.commit()
    active = [v for v in _wilayah_versions(session) if v.is_active]
    assert [v.id for v in active] == [result.version_id]
    session.expire_all()
    assert session.get(Village, "12.12.01.2003").name == "Hutanamora Baru"
    # Desa B tetap ada (usaha lama tetap merujuk), tetapi pada versi lama.
    assert session.get(Village, "12.12.02.2003").reference_version_id != result.version_id

    client: TestClient = as_user(world.users.staf)
    districts = client.get("/api/reference/districts").json()
    assert [d["code"] for d in districts["items"]] == ["12.12.01"]
    assert districts["version"]["is_example"] is False
    villages = client.get("/api/reference/villages", params={"district_code": "12.12.01"}).json()
    assert [(v["code"], v["name"]) for v in villages["items"]] == [
        ("12.12.01.2003", "Hutanamora Baru")
    ]


def test_main_prints_summary_then_already_loaded(
    migrated_database: str, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.conftest import truncate_all

    try:
        wi.main(["--file", str(wi.OFFICIAL_FILE)])
        assert "16 kecamatan, 231 desa, 13 kelurahan" in capsys.readouterr().out
        wi.main(["--file", str(wi.OFFICIAL_FILE)])
        assert "sudah dimuat" in capsys.readouterr().out
    finally:
        truncate_all()


def test_main_rejection_exits_1_with_violations(
    migrated_database: str, tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "rusak.csv"
    path.write_text(HEADER + "12.12.01,Balige,12.12.01.209,X,Desa\n", encoding="utf-8")
    with pytest.raises(SystemExit) as info:
        wi.main(["--file", str(path)])
    assert info.value.code == 1
    err = capsys.readouterr().err
    assert "1 pelanggaran" in err and "KODE_DESA_TIDAK_SAH" in err
