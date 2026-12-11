"""Pencatatan pencocokan PDF (fitur 003 T037; R4, FR-005, data-model §3).

Lembar yang diisi di sini adalah **lembar sintetis buatan uji**, bukan hasil pemeriksaan PDF oleh
manusia. Pencocokan nyata terhadap PDF di `Referensi/` tetap BELUM DILAKUKAN (⏳).
"""

import json

import pytest
from sqlalchemy import func, select

from app.models.kbli import KbliPdfCheck, KbliPdfCheckItem
from app.models.wilayah import ReferenceVersion
from app.services.standardization import kbli_ingest
from app.services.standardization import kbli_pdf_check as pdf
from tests.conftest import World

FILL_KEYS = ("judul_sesuai", "uraian_sesuai", "cakupan_pengecualian_sesuai")
SEED = 20261209


@pytest.fixture
def kbli_world(world: World) -> World:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    return world


def _version(world: World) -> ReferenceVersion:
    return world.session.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )


def _synthetic_filled_sheet(world: World, *, false_at: int | None = None) -> dict:
    sheet = pdf.sample_sheet(world.session, SEED)
    for item in sheet["items"]:
        for key in FILL_KEYS:
            item[key] = True
        item["catatan"] = None
    if false_at is not None:
        sheet["items"][false_at]["judul_sesuai"] = False
        sheet["items"][false_at]["catatan"] = "uji: judul berbeda"
    return sheet


def test_all_true_records_check_and_marks_version_matched(kbli_world: World) -> None:
    session = kbli_world.session
    check = pdf.record_sheet(session, _synthetic_filled_sheet(kbli_world),
                             checker_username=kbli_world.users.staf.username)
    session.commit()
    assert check.result == "SESUAI"
    assert check.sample_seed == SEED
    assert check.checker_id == kbli_world.users.staf.id
    assert check.item_counts == {"KATEGORI": 5, "GOLONGAN_POKOK": 5, "GOLONGAN": 5,
                                 "SUBGOLONGAN": 5, "KELOMPOK": 10}
    items = session.scalar(
        select(func.count()).select_from(KbliPdfCheckItem)
        .where(KbliPdfCheckItem.check_id == check.id)
    )
    assert items == 30
    session.expire_all()
    version = _version(kbli_world)
    assert version.pdf_match_status == "DICOCOKKAN"
    assert version.pdf_matched_by == kbli_world.users.staf.id
    assert version.pdf_matched_at is not None


def test_one_false_keeps_belum_dicocokkan(kbli_world: World) -> None:
    session = kbli_world.session
    check = pdf.record_sheet(session, _synthetic_filled_sheet(kbli_world, false_at=4),
                             checker_username=kbli_world.users.staf.username)
    session.commit()
    assert check.result == "TIDAK_SESUAI"
    false_items = list(session.scalars(
        select(KbliPdfCheckItem).where(KbliPdfCheckItem.check_id == check.id,
                                       KbliPdfCheckItem.title_ok.is_(False))
    ))
    assert len(false_items) == 1 and false_items[0].note == "uji: judul berbeda"
    session.expire_all()
    assert _version(kbli_world).pdf_match_status == "BELUM_DICOCOKKAN"


@pytest.mark.parametrize("who", ["operator_a", "pimpinan"])
def test_checker_must_be_staff(kbli_world: World, who: str) -> None:
    session = kbli_world.session
    with pytest.raises(pdf.PdfCheckError):
        pdf.record_sheet(session, _synthetic_filled_sheet(kbli_world),
                         checker_username=getattr(kbli_world.users, who).username)
    session.rollback()
    assert session.scalar(select(func.count()).select_from(KbliPdfCheck)) == 0
    assert _version(kbli_world).pdf_match_status == "BELUM_DICOCOKKAN"


def test_sample_cli_writes_only_to_reference_local(kbli_world: World, tmp_path,
                                                   monkeypatch) -> None:
    monkeypatch.setattr(pdf, "REFERENCE_LOCAL_DIR", tmp_path)
    out = tmp_path / "lembar_periksa_kbli.json"
    pdf.main(["sample", "--seed", str(SEED), "--out", str(out)])
    sheet = json.loads(out.read_text(encoding="utf-8"))
    assert len(sheet["items"]) == 30
    assert all(item[key] is None for item in sheet["items"] for key in FILL_KEYS)
    outside = tmp_path.parent / "di_luar_reference_local.json"
    with pytest.raises(SystemExit) as excinfo:
        pdf.main(["sample", "--seed", str(SEED), "--out", str(outside)])
    assert excinfo.value.code == 1
    assert not outside.exists()


def test_record_cli_with_synthetic_sheet(kbli_world: World, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(pdf, "REFERENCE_LOCAL_DIR", tmp_path)
    path = tmp_path / "lembar_uji_sintetis.json"
    path.write_text(json.dumps(_synthetic_filled_sheet(kbli_world)), encoding="utf-8")
    kbli_world.session.commit()
    pdf.main(["record", "--file", str(path), "--checker", kbli_world.users.staf.username])
    kbli_world.session.expire_all()
    assert _version(kbli_world).pdf_match_status == "DICOCOKKAN"
