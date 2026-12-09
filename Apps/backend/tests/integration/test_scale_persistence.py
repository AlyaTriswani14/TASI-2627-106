"""Skala usaha tersimpan, dihitung ulang, dan dapat dipratinjau (FR-026–FR-028, R13–R14; T086).

Data sintetis saja. Pergantian versi aturan memakai versi uji berlabel unik; di akhir uji versi
`pp7-2021-v1` diaktifkan kembali karena `rule_versions` tidak dikosongkan antar-uji (KT-98) dan
trigger 0006 menolak DELETE.
"""

import uuid

import pytest
from sqlalchemy import func, select, update

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.revisions import BusinessRevision
from app.models.rules import RuleVersion
from app.services.quality import recompute_scale
from app.services.quality.rules import canonical_sha256
from app.services.quality.scale import SCALE_LOGIC_VERSION, classify_by_capital
from tests.conftest import World
from tests.integration.test_businesses import create, key, update_body
from tests.integration.test_capital_provenance import committed  # noqa: F401 (fixture)

BELUM = "BELUM_DAPAT_DITENTUKAN"
PP7 = "pp7-2021-v1"


def _active_scale_rule(db) -> RuleVersion:
    return db.scalar(
        select(RuleVersion).where(RuleVersion.kind == "SKALA_USAHA", RuleVersion.is_active)
    )


def _stored(world: World, business_id) -> Business:
    world.session.expire_all()
    return world.session.get(Business, uuid.UUID(str(business_id)))


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


# --- Formulir ---------------------------------------------------------------------------------

def test_create_and_update_store_scale_per_criterion(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    response = create(client, capital_idr=300_000_000, annual_sales_band="S4")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["scale"]["by_capital"]["value"] == "MIKRO"
    assert body["scale"]["by_capital"]["label"] == "Usaha Mikro"
    assert body["scale"]["by_sales"] == {
        "value": BELUM, "label": "Belum dapat ditentukan",
        "reason": "KISARAN_MELINTASI_BATAS", "reason_label": "Kisaran penjualan melintasi batas",
    }
    assert body["scale"]["rule_version"] == PP7
    assert body["scale"]["rule_is_example"] is True
    assert body["scale"]["single_policy_status"] == "BELUM_AKTIF"
    assert "tanah dan bangunan" in body["scale"]["note"]
    assert body["scale"]["computed_at"] is not None

    business = _stored(world, body["id"])
    active = _active_scale_rule(world.session)
    assert (business.scale_by_capital, business.scale_by_capital_reason) == ("MIKRO", None)
    assert (business.scale_by_sales, business.scale_by_sales_reason) == (
        BELUM, "KISARAN_MELINTASI_BATAS"
    )
    assert business.scale_rule_version_id == active.id
    assert business.scale_logic_version == SCALE_LOGIC_VERSION
    assert business.scale_computed_at is not None

    changed = client.put(
        f"/api/businesses/{body['id']}",
        json=update_body(body, capital_idr=2_000_000_000, annual_sales_band="S1"),
        headers=key(),
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["scale"]["by_capital"]["value"] == "KECIL"
    assert changed.json()["scale"]["by_sales"]["value"] == "MIKRO"
    business = _stored(world, body["id"])
    assert (business.scale_by_capital, business.scale_by_sales) == ("KECIL", "MIKRO")
    assert business.scale_by_sales_reason is None

    # Snapshot revisi memuat skala pada saat perubahan (R14).
    snapshots = {
        r.revision: r.business_snapshot
        for r in world.session.scalars(
            select(BusinessRevision).where(BusinessRevision.business_id == business.id)
        )
    }
    assert snapshots[1]["scale_by_capital"] == "MIKRO"
    assert snapshots[1]["scale_by_sales"] == BELUM
    assert snapshots[2]["scale_by_capital"] == "KECIL"
    assert snapshots[2]["scale_logic_version"] == SCALE_LOGIC_VERSION

    # Daftar dan detail memuat ScaleResult (contracts 002 §3.2).
    detail = client.get(f"/api/businesses/{body['id']}").json()
    assert detail["scale"]["by_capital"]["value"] == "KECIL"
    items = client.get("/api/businesses").json()["items"]
    item = next(i for i in items if i["id"] == body["id"])
    assert item["scale"]["by_sales"]["value"] == "MIKRO"


def test_zero_capital_and_empty_band(world: World, as_user) -> None:
    # Modal wajib pada formulir (REQUIRED_SUBMIT_FIELDS); modal kosong diuji lewat impor (baris 21).
    client = as_user(world.users.operator_a)
    response = create(client, capital_idr=0, annual_sales_band=None)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["scale"]["by_capital"]["value"] == "MIKRO"
    assert body["scale"]["by_sales"]["reason"] == "KISARAN_KOSONG"
    assert body["scale"]["by_sales"]["reason_label"] == "Data kisaran penjualan belum tersedia"


# --- Impor ------------------------------------------------------------------------------------

def test_import_commit_fills_scale(committed) -> None:  # noqa: F811
    by_row = committed["by_row"]
    for row, business in by_row.items():
        assert business.scale_rule_version_id is not None, row
        assert business.scale_logic_version == SCALE_LOGIC_VERSION, row
        assert business.scale_computed_at is not None, row
        # Kisaran penjualan tidak dipetakan pada fixture impor.
        assert (business.scale_by_sales, business.scale_by_sales_reason) == (
            BELUM, "KISARAN_KOSONG"
        ), row
    assert by_row[6].scale_by_capital == "MIKRO"  # "2,5 jt"
    assert (by_row[21].scale_by_capital, by_row[21].scale_by_capital_reason) == (
        BELUM, "MODAL_KOSONG"
    )


# --- Hitung ulang dan pergantian versi aturan --------------------------------------------------

@pytest.fixture
def restore_pp7(world: World):
    yield
    db = world.session
    db.rollback()
    db.execute(update(RuleVersion).where(RuleVersion.kind == "SKALA_USAHA")
               .values(is_active=False))
    db.execute(update(RuleVersion).where(RuleVersion.kind == "SKALA_USAHA",
                                         RuleVersion.version_label == PP7)
               .values(is_active=True))
    db.commit()


def test_recompute_updates_stale_and_is_idempotent(world: World, as_user, restore_pp7) -> None:
    db = world.session
    client = as_user(world.users.operator_a)
    created = create(client, capital_idr=300_000_000, annual_sales_band="S2").json()
    # Usaha `world` dibuat langsung tanpa skala (sebelum hitung ulang pertama).
    assert _stored(world, world.businesses.a.id).scale_rule_version_id is None
    pp7 = _active_scale_rule(db)
    pp7_sha, pp7_content = pp7.content_sha256, dict(pp7.content)

    revisions_before, audits_before = _count(db, BusinessRevision), _count(db, AuditEvent)
    assert recompute_scale.recompute(db) == 2  # usaha a dan b dari `world`
    assert recompute_scale.recompute(db) == 0
    assert _stored(world, world.businesses.a.id).scale_by_capital == "MIKRO"  # 1 juta

    # Versi aturan uji: batas Usaha Mikro menurut modal diturunkan menjadi Rp100 juta.
    content = dict(pp7_content)
    content["capital_upper_bounds"] = {"MIKRO": 100_000_000, "KECIL": 5_000_000_000,
                                       "MENENGAH": 10_000_000_000}
    test_rule = RuleVersion(
        kind="SKALA_USAHA", version_label=f"uji-{uuid.uuid4().hex[:8]}",
        source_reference="Versi uji sintetis", content=content,
        content_sha256=canonical_sha256(content), is_example=True, is_active=False,
    )
    db.add(test_rule)
    db.flush()
    db.execute(update(RuleVersion).where(RuleVersion.id == pp7.id).values(is_active=False))
    db.execute(update(RuleVersion).where(RuleVersion.id == test_rule.id).values(is_active=True))
    db.commit()

    assert recompute_scale.recompute(db) == 3
    assert recompute_scale.recompute(db) == 0
    business = _stored(world, created["id"])
    assert business.scale_by_capital == "KECIL"
    assert business.scale_rule_version_id == test_rule.id
    assert business.scale_logic_version == SCALE_LOGIC_VERSION
    assert client.get(f"/api/businesses/{created['id']}").json()["scale"]["rule_version"] == (
        test_rule.version_label
    )

    # Hitung ulang tidak membuat revisi atau audit (tafsiran 4).
    assert _count(db, BusinessRevision) == revisions_before
    assert _count(db, AuditEvent) == audits_before

    # Isi dan checksum pp7-2021-v1 utuh; nilai lama dapat direproduksi.
    db.expire_all()
    pp7_again = db.get(RuleVersion, pp7.id)
    assert pp7_again.content_sha256 == pp7_sha
    assert pp7_again.content == pp7_content
    assert classify_by_capital(300_000_000, pp7_again.content) == ("MIKRO", None)


def test_recompute_command_prints_count_only(world: World, capsys, restore_pp7) -> None:
    recompute_scale.main([])
    first = capsys.readouterr().out.strip()
    recompute_scale.main([])
    second = capsys.readouterr().out.strip()
    assert first.endswith("2 usaha diperbarui.")
    assert second.endswith("0 usaha diperbarui.")


# --- Endpoint pratinjau dan referensi (contracts 002 §3.4) ------------------------------------

def test_scale_preview_stores_nothing(world: World, as_user) -> None:
    db = world.session
    client = as_user(world.users.operator_a)
    counts = (_count(db, Business), _count(db, BusinessRevision), _count(db, AuditEvent))
    response = client.get("/api/scale-preview",
                          params={"capital_idr": 300_000_000, "annual_sales_band": "S4"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "computed_at" not in body
    assert body["by_capital"]["value"] == "MIKRO"
    assert body["by_sales"]["reason"] == "KISARAN_MELINTASI_BATAS"
    assert body["single_policy_status"] == "BELUM_AKTIF"
    empty = client.get("/api/scale-preview").json()
    assert empty["by_capital"]["reason"] == "MODAL_KOSONG"
    assert empty["by_sales"]["reason"] == "KISARAN_KOSONG"
    unknown = client.get("/api/scale-preview", params={"annual_sales_band": "S9"}).json()
    assert unknown["by_sales"]["reason"] == "KISARAN_TIDAK_DIKENAL"
    assert client.get("/api/scale-preview", params={"capital_idr": -1}).status_code == 422
    assert (_count(db, Business), _count(db, BusinessRevision), _count(db, AuditEvent)) == counts
    db.expire_all()
    assert _stored(world, world.businesses.a.id).scale_rule_version_id is None


def test_scale_rule_reference(world: World, as_user) -> None:
    body = as_user(world.users.staf).get("/api/reference/scale-rule").json()
    assert body["version"] == PP7
    assert body["source_reference"] == "PP 7/2021 Pasal 35 ayat (3) dan (5)"
    assert body["is_example"] is True
    assert body["single_policy"] == {"status": "BELUM_AKTIF"}
    assert body["capital_upper_bounds"]["MIKRO"] == 1_000_000_000
    assert body["sales_upper_bounds"]["MENENGAH"] == 50_000_000_000
    assert body["sales_band_ranges"]["status"] == "contoh, menunggu konfirmasi dinas"
    assert "tanah dan bangunan" in body["note"]


@pytest.mark.parametrize("path", ["/api/reference/scale-rule", "/api/scale-preview"])
def test_scale_endpoints_access(world: World, as_user, path: str) -> None:
    assert as_user(world.users.operator_a).get(path).status_code == 200
    assert as_user(world.users.staf).get(path).status_code == 200
    assert as_user(world.users.pimpinan).get(path).status_code == 403
    assert as_user(world.users.operator_tanpa_desa).get(path).status_code == 403
    assert as_user(None).get(path).status_code == 401
