"""Ingest kamus KBLI 2025 resmi (fitur 003 T035; SC-001, SC-002, US1 #1–#4, FR-001–FR-006).

Memakai `Apps/data/reference/Kamus_KBLI_2025.xlsx` (dilacak Git). Fixture rusak dari kamus mini
dibuat di memori.
"""

import re

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.kbli import KBLI_CODE_PATTERNS, KbliEntry
from app.models.wilayah import ReferenceVersion
from app.services.standardization import kbli_ingest
from tests.conftest import World
from tests.fixtures import xlsx_builder as builder

OFFICIAL_SHA256 = "d29cce653e1300a724753a129a9a0eb7579af032563dab7e746c2bdb070b167d"
OFFICIAL_COUNTS = {
    "KATEGORI": 22, "GOLONGAN_POKOK": 87, "GOLONGAN": 257, "SUBGOLONGAN": 519, "KELOMPOK": 1559,
}


def _kbli_versions(session: Session) -> list[ReferenceVersion]:
    return list(session.scalars(select(ReferenceVersion).where(ReferenceVersion.kind == "KBLI")))


def _entry_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(KbliEntry))


@pytest.fixture
def loaded(db_session: Session):
    result = kbli_ingest.ingest_file(db_session, kbli_ingest.OFFICIAL_FILE)
    db_session.commit()
    return result


def test_official_file_loads_with_counts_checksum_publication(
    db_session: Session, loaded
) -> None:
    assert loaded.status == "DIMUAT"
    (version,) = _kbli_versions(db_session)
    assert version.id == loaded.version_id
    assert version.is_active is True
    assert version.is_example is False
    assert version.source_filename == "Kamus_KBLI_2025.xlsx"
    assert version.source_sha256 == OFFICIAL_SHA256
    assert "Peraturan BPS Nomor 7 Tahun 2025" in version.publication
    assert "03100.25003" in version.publication
    assert version.entry_counts == OFFICIAL_COUNTS
    assert version.pdf_match_status == "BELUM_DICOCOKKAN"
    assert version.pdf_matched_at is None and version.pdf_matched_by is None
    assert version.loaded_by is None  # alat internal tanpa --actor
    rows = db_session.execute(
        select(KbliEntry.level, func.count()).group_by(KbliEntry.level)
    ).all()
    assert dict(rows) == OFFICIAL_COUNTS


def test_no_orphans_and_no_lost_leading_zero(db_session: Session, loaded) -> None:
    entries = list(db_session.scalars(select(KbliEntry)))
    codes = {e.code for e in entries}
    orphans = [e.code for e in entries if e.level != "KATEGORI" and e.parent_code not in codes]
    assert orphans == []
    for e in entries:
        assert re.match(KBLI_CODE_PATTERNS[e.level], e.code), e.code
        assert e.book_page.isdigit() and e.pdf_page.isdigit()
    # Nol awal utuh: kelompok di kategori A diawali "0".
    assert "01111" in codes and "1111" not in codes
    leading_zero = [e for e in entries if e.level == "KELOMPOK" and e.code.startswith("0")]
    assert leading_zero


def test_reload_same_file_reports_already_loaded(db_session: Session, loaded) -> None:
    before = _entry_count(db_session)
    again = kbli_ingest.ingest_file(db_session, kbli_ingest.OFFICIAL_FILE)
    db_session.commit()
    assert again.status == "SUDAH_DIMUAT"
    assert again.version_id == loaded.version_id
    assert len(_kbli_versions(db_session)) == 1
    assert _entry_count(db_session) == before


def test_broken_file_after_active_version_writes_nothing(db_session: Session, loaded) -> None:
    before = _entry_count(db_session)
    data, _, _ = builder.build_kbli_broken()["kode_numerik"]
    with pytest.raises(kbli_ingest.KbliIngestRejected) as excinfo:
        kbli_ingest.ingest_bytes(db_session, data, "rusak.xlsx")
    db_session.rollback()
    assert excinfo.value.violations
    (version,) = _kbli_versions(db_session)
    assert version.id == loaded.version_id and version.is_active is True
    assert _entry_count(db_session) == before


def test_mini_dictionary_replaces_active_version_atomically(db_session: Session, loaded) -> None:
    result = kbli_ingest.ingest_bytes(
        db_session, builder.build_kbli_mini(), "kamus_mini.xlsx",
        expected_counts=builder.KBLI_MINI_COUNTS,
    )
    db_session.commit()
    versions = {v.id: v for v in _kbli_versions(db_session)}
    assert len(versions) == 2
    assert versions[result.version_id].is_active is True
    assert versions[loaded.version_id].is_active is False  # versi lama tetap tersimpan
    assert _entry_count(db_session) == sum(OFFICIAL_COUNTS.values()) + sum(
        builder.KBLI_MINI_COUNTS.values()
    )


def test_actor_staff_recorded(world: World) -> None:
    session = world.session
    result = kbli_ingest.ingest_file(
        session, kbli_ingest.OFFICIAL_FILE, actor_username=world.users.staf.username
    )
    session.commit()
    version = session.get(ReferenceVersion, result.version_id)
    assert version.loaded_by == world.users.staf.id


@pytest.mark.parametrize("who", ["operator_a", "pimpinan"])
def test_actor_operator_or_leader_rejected(world: World, who: str) -> None:
    session = world.session
    with pytest.raises(kbli_ingest.KbliIngestError):
        kbli_ingest.ingest_file(
            session, kbli_ingest.OFFICIAL_FILE,
            actor_username=getattr(world.users, who).username,
        )
    session.rollback()
    assert _kbli_versions(session) == []


def test_unknown_actor_rejected(db_session: Session) -> None:
    with pytest.raises(kbli_ingest.KbliIngestError):
        kbli_ingest.ingest_file(db_session, kbli_ingest.OFFICIAL_FILE, actor_username="tidak.ada")


def test_cli_twice_reports_already_loaded(clean_db: str, capsys) -> None:
    kbli_ingest.main(["--file", str(kbli_ingest.OFFICIAL_FILE)])
    first = capsys.readouterr().out
    kbli_ingest.main(["--file", str(kbli_ingest.OFFICIAL_FILE)])
    second = capsys.readouterr().out
    assert "22/87/257/519/1559" in first
    assert "sudah dimuat" in second.lower()


def test_cli_broken_file_exits_with_violations(clean_db: str, tmp_path, capsys) -> None:
    data, _, _ = builder.build_kbli_broken()["judul_kosong"]
    path = tmp_path / "rusak.xlsx"
    path.write_bytes(data)
    with pytest.raises(SystemExit) as excinfo:
        kbli_ingest.main(["--file", str(path)])
    assert excinfo.value.code == 1
    err = capsys.readouterr().err
    assert "Golongan Pokok" in err and "JUMLAH_SALAH" in err
