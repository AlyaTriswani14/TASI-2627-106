"""Seed sintetis deterministik (T025; FR-037, research R21, KT-23, KT-27, KT-28)."""

import json
from collections import Counter

import pytest
from sqlalchemy import bindparam, func, select, text
from sqlalchemy.orm import Session

from app import seed as seed_module
from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.revisions import BusinessRevision
from app.models.users import User
from app.models.wilayah import District, Village
from app.services.audit import ACTOR_LABELS, IDENTITY_FIELDS, VALUE_ALLOWLIST

SEED_PASSWORD = "kata-sandi-seed-uji"
TABLES = (
    "reference_versions", "districts", "villages", "users", "businesses", "business_identity",
    "business_revisions", "audit_events",
)


def _run(session: Session) -> None:
    seed_module.seed(session, SEED_PASSWORD, reset=True)
    session.commit()


def _snapshot(session: Session) -> dict:
    counts = {t: session.scalar(text(f"SELECT count(*) FROM {t}")) for t in TABLES}
    ids = {
        "users": sorted(str(i) for i in session.scalars(select(User.id))),
        "businesses": sorted(str(i) for i in session.scalars(select(Business.id))),
    }
    return {"counts": counts, "ids": ids}


@pytest.fixture
def seeded(db_session: Session) -> Session:
    _run(db_session)
    return db_session


def test_reset_twice_gives_same_ids_and_counts(seeded: Session) -> None:
    first = _snapshot(seeded)
    _run(seeded)
    assert _snapshot(seeded) == first


def test_regions_toba_kepmendagri_kt188(seeded: Session) -> None:
    """KT-188: seed memuat wilayah Kemendagri Kabupaten Toba asli, bukan wilayah sintetis."""
    from app.models.wilayah import ReferenceVersion

    (version,) = seeded.scalars(
        select(ReferenceVersion).where(ReferenceVersion.kind == "WILAYAH")
    ).all()
    assert version.is_active is True and version.is_example is False
    assert version.source_filename == "wilayah_toba_kepmendagri_2025.csv"
    assert version.entry_counts == {"KECAMATAN": 16, "DESA": 231, "KELURAHAN": 13}
    assert seeded.scalar(select(func.count()).select_from(District)) == 16
    assert seeded.scalar(select(func.count()).select_from(Village)) == 244
    assert all(d.code.startswith("12.12.") for d in seeded.scalars(select(District)))
    villages = {v.code: v for v in seeded.scalars(select(Village))}
    a, a2, b = villages["12.12.01.2003"], villages["12.12.01.2006"], villages["12.12.02.2003"]
    assert (a.name, a2.name, b.name) == ("Hutanamora", "Matio", "Sintong Marnipi")
    assert a.district_code == a2.district_code == "12.12.01"
    assert b.district_code == "12.12.02"
    assert seeded.get(District, "12.12.01").name == "Balige"
    assert seeded.get(District, "12.12.02").name == "Laguboti"
    _run(seeded)
    assert [v.id for v in seeded.scalars(
        select(ReferenceVersion).where(ReferenceVersion.kind == "WILAYAH")
    )] == [version.id]


def test_four_accounts_and_a2_without_operator(seeded: Session) -> None:
    users = seeded.scalars(select(User)).all()
    assert sorted(u.username for u in users) == [
        "operator.desa.a", "operator.desa.b", "pimpinan", "staf.dinas",
    ]
    a2 = seeded.get(Village, "12.12.01.2006")
    assert a2 is not None
    assert all(u.village_code != a2.code for u in users)
    assert all(SEED_PASSWORD not in u.password_hash for u in users)


def test_businesses_seed_properties(seeded: Session) -> None:
    businesses = seeded.scalars(select(Business)).all()
    assert len(businesses) >= 6
    identities = {i.business_id: i for i in seeded.scalars(select(BusinessIdentity))}
    for business in businesses:
        identity = identities[business.id]
        assert identity.nik and identity.nik.startswith("0999") and len(identity.nik) == 16
        assert business.data_origin == "DATA_AWAL_SINTETIS"
        assert business.last_verified_at is None and business.verified_by is None
        assert business.revision == 1
        assert business.created_by is None and business.updated_by is None
    # Nol awal utuh pada NIK, NIB, dan telepon.
    assert any(b.nib and b.nib.startswith("0") for b in businesses)
    assert any(i.phone and i.phone.startswith("0800") for i in identities.values())


def test_duplicate_trigger_pairs_present(seeded: Session) -> None:
    rows = seeded.execute(
        select(Business.village_code, BusinessIdentity.nik, BusinessIdentity.owner_name_norm,
               Business.business_name_norm)
        .join(BusinessIdentity, BusinessIdentity.business_id == Business.id)
    ).all()
    nik_counts = Counter((r.village_code, r.nik) for r in rows)
    name_counts = Counter((r.village_code, r.owner_name_norm, r.business_name_norm) for r in rows)
    assert any(n > 1 for n in nik_counts.values()), "pasangan NIK sama dalam satu desa"
    assert any(n > 1 for n in name_counts.values()), "pasangan nama sama setelah normalisasi"


def test_one_revision_per_business_with_seed_origin(seeded: Session) -> None:
    for business in seeded.scalars(select(Business)):
        revisions = seeded.scalars(
            select(BusinessRevision).where(BusinessRevision.business_id == business.id)
        ).all()
        assert len(revisions) == 1
        revision = revisions[0]
        assert revision.revision == 1 and revision.created_by is None
        assert revision.business_snapshot["data_origin"] == "DATA_AWAL_SINTETIS"
        assert "nik" not in revision.business_snapshot
        assert revision.identity_snapshot["nik"] == seeded.get(BusinessIdentity, business.id).nik


def test_one_system_created_audit_per_business(seeded: Session) -> None:
    identities = seeded.scalars(select(BusinessIdentity)).all()
    free_texts = [
        value
        for b in seeded.scalars(select(Business))
        for value in (b.business_name, b.business_type_raw, b.main_product_description, b.nib)
        if value
    ]
    for business in seeded.scalars(select(Business)):
        events = seeded.scalars(
            select(AuditEvent).where(AuditEvent.business_id == business.id)
        ).all()
        assert len(events) == 1
        event = events[0]
        assert event.action == "BUSINESS_CREATED"
        assert event.actor_kind == "SISTEM_DATA_AWAL" and event.actor_user_id is None
        assert ACTOR_LABELS[event.actor_kind] == "sistem (data awal sintetis)"
        assert event.reason == "DATA_AWAL_SINTETIS"
        assert event.revision_before is None and event.revision_after == 1
        changes = {c["field"]: c for c in event.changes}
        assert changes["data_origin"] == {
            "field": "data_origin", "old": None, "new": "DATA_AWAL_SINTETIS",
        }
        for change in event.changes:
            if "old" in change or "new" in change:
                assert change["field"] in VALUE_ALLOWLIST
            elif change.get("identity"):
                assert change["field"] in IDENTITY_FIELDS
            else:
                assert change == {"field": change["field"], "redacted": True}
    # Tidak ada nilai identitas, NIB, atau teks bebas di audit.
    dumped = json.dumps([e.changes for e in seeded.scalars(select(AuditEvent))])
    for identity in identities:
        for value in (identity.nik, identity.owner_name, identity.phone, identity.address):
            assert value is None or value not in dumped
    for value in free_texts:
        assert value not in dumped


def test_seed_fails_clearly_without_password(db_session: Session) -> None:
    with pytest.raises(seed_module.SeedError, match="SEED_DEMO_PASSWORD"):
        seed_module.seed(db_session, "", reset=True)
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


def test_main_exits_with_message_without_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class _Settings:
        SEED_DEMO_PASSWORD = ""

    monkeypatch.setattr(seed_module, "get_settings", lambda: _Settings())
    # Gagal sebelum menyentuh basis data mana pun.
    monkeypatch.setattr(seed_module, "new_session", lambda: pytest.fail("DB tidak boleh dibuka"))
    with pytest.raises(SystemExit) as info:
        seed_module.main(["--reset"])
    assert info.value.code == 1
    assert "SEED_DEMO_PASSWORD" in capsys.readouterr().err


def test_seed_without_reset_refuses_existing_data(seeded: Session) -> None:
    with pytest.raises(seed_module.SeedError, match="--reset"):
        seed_module.seed(seeded, SEED_PASSWORD, reset=False)


def test_seed_fills_identity_keys_fitur_002(seeded: Session) -> None:
    """Fitur 002 T025: kunci identitas usaha contoh terisi (R10)."""
    from app.services.quality.identity_keys import identity_key

    rows = seeded.execute(
        select(Business.business_type_raw, Business.business_type_key,
               BusinessIdentity.owner_name, BusinessIdentity.owner_name_key)
        .join(BusinessIdentity, BusinessIdentity.business_id == Business.id)
    ).all()
    assert rows
    for type_raw, type_key, owner, owner_key in rows:
        assert type_key == identity_key(type_raw)
        assert owner_key == identity_key(owner)


def test_reset_clears_import_tables_but_keeps_rules(seeded: Session) -> None:
    """Fitur 002 T025: --reset mengosongkan tabel impor; rule_versions tidak dikosongkan."""
    for table in ("import_batches", "import_source_files", "import_rows",
                  "duplicate_staff_markings"):
        assert table in seed_module.RESET_TABLES
    assert "rule_versions" not in seed_module.RESET_TABLES
    staff_id = seeded.scalar(select(User.id).where(User.role == "STAF_DINAS"))
    seeded.execute(
        text(
            "INSERT INTO import_batches (id, status, file_sha256, file_size, sheets, "
            "uploaded_by) VALUES (gen_random_uuid(), 'UNGGAHAN', repeat('a', 64), 1, "
            "'[]'::jsonb, :u)"
        ),
        {"u": staff_id},
    )
    seeded.commit()
    _run(seeded)
    assert seeded.scalar(text("SELECT count(*) FROM import_batches")) == 0
    # Versi bawaan migrasi 0006 tetap ada. Jumlah persis tidak diperiksa karena uji pergantian versi
    # (test_scale_persistence, T086) menyisipkan versi uji yang tidak dapat dihapus (trigger 0006).
    labels = set(seeded.scalars(text("SELECT version_label FROM rule_versions")))
    assert {"pp7-2021-v1", "modal-v1"} <= labels


DINAS_RULE_KINDS = ("ATURAN_PENGODEAN_KBLI", "GLOSARIUM_P2A", "PADANAN_KLASTER")


def _dinas_rules(session: Session) -> list[tuple]:
    return [
        tuple(row) for row in session.execute(
            text(
                "SELECT kind, version_label, content, is_example, content_sha256 "
                "FROM rule_versions WHERE is_active AND kind IN :kinds ORDER BY kind"
            ).bindparams(bindparam("kinds", expanding=True)),
            {"kinds": list(DINAS_RULE_KINDS)},
        )
    ]


def test_seed_keeps_three_empty_dinas_rules_fitur_003(seeded: Session) -> None:
    """Fitur 003 T016 (US6 #1, data-model §5): tiga aturan dinas kosong, bukan contoh."""
    from app.services.quality.rules import canonical_sha256

    first = _dinas_rules(seeded)
    assert [(k, label, content, example) for k, label, content, example, _ in first] == [
        (kind, "menunggu-dokumen-dinas", {"entries": []}, False)
        for kind in sorted(DINAS_RULE_KINDS)
    ]
    assert all(sha == canonical_sha256({"entries": []}) for *_, sha in first)
    # Tidak ada versi lain (mis. entri contoh) untuk ketiga jenis.
    total = seeded.scalar(
        text("SELECT count(*) FROM rule_versions WHERE kind IN "
             "('ATURAN_PENGODEAN_KBLI', 'GLOSARIUM_P2A', 'PADANAN_KLASTER')")
    )
    assert total == 3
    _run(seeded)
    assert _dinas_rules(seeded) == first


def test_reset_clears_benchmark_tables_fitur_003(seeded: Session) -> None:
    """Fitur 003 T031: --reset mengosongkan manifest, run, hasil, dan log pemanggilan."""
    from tests.integration import fitur003_rows as rows

    for table in ("model_calls", "benchmark_record_results", "benchmark_runs", "dev_manifests"):
        assert table in seed_module.RESET_TABLES
    staff_id = seeded.scalar(select(User.id).where(User.role == "STAF_DINAS"))
    manifest_id = rows.insert_manifest(seeded, staff_id)
    run_id = rows.insert_run(seeded, staff_id, manifest_id)
    rows.insert_result(seeded, run_id)
    rows.insert_call(seeded, run_id)
    seeded.commit()
    _run(seeded)
    for table in ("model_calls", "benchmark_record_results", "benchmark_runs", "dev_manifests"):
        assert seeded.scalar(text(f"SELECT count(*) FROM {table}")) == 0
    assert len(_dinas_rules(seeded)) == 3


def test_load_dinas_rules_reports_waiting_fitur_003(seeded: Session) -> None:
    """Fitur 003 T029: status turunan dari versi aktif di basis data."""
    from app.services.standardization.dinas_rules import load_dinas_rules

    states = load_dinas_rules(seeded)
    assert sorted(states) == sorted(DINAS_RULE_KINDS)
    assert {s.status for s in states.values()} == {"MENUNGGU_DOKUMEN_DINAS"}
    assert {s.entry_count for s in states.values()} == {0}


def test_seed_loads_official_kbli_once_fitur_003(seeded: Session) -> None:
    """Fitur 003 T045: seed memuat kamus resmi lewat ingest (alat internal), idempoten."""
    from app.models.wilayah import ReferenceVersion

    def kbli_versions() -> list[ReferenceVersion]:
        return list(seeded.scalars(
            select(ReferenceVersion).where(ReferenceVersion.kind == "KBLI")
        ))

    (version,) = kbli_versions()
    assert version.is_active is True
    assert version.entry_counts == {
        "KATEGORI": 22, "GOLONGAN_POKOK": 87, "GOLONGAN": 257, "SUBGOLONGAN": 519,
        "KELOMPOK": 1559,
    }
    assert version.pdf_match_status == "BELUM_DICOCOKKAN"
    assert version.loaded_by is None
    entries = seeded.scalar(text("SELECT count(*) FROM kbli_entries"))
    assert entries == 22 + 87 + 257 + 519 + 1559
    _run(seeded)
    assert [v.id for v in kbli_versions()] == [version.id]
    assert seeded.scalar(text("SELECT count(*) FROM kbli_entries")) == entries


def test_seed_builds_retrieval_indexes_once_fitur_003(seeded: Session) -> None:
    """Fitur 003 T084: seed membangun indeks BM25 dan embedding simulasi untuk versi aktif."""
    from app.models.retrieval import RetrievalIndex
    from app.models.wilayah import ReferenceVersion

    active = seeded.scalar(
        select(ReferenceVersion.id).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )

    def indexes() -> list[tuple]:
        return [
            (r.id, r.kind, r.is_simulated)
            for r in seeded.scalars(
                select(RetrievalIndex)
                .where(RetrievalIndex.kbli_version_id == active)
                .order_by(RetrievalIndex.kind)
            )
        ]

    rows = indexes()
    assert [(kind, sim) for _, kind, sim in rows] == [("BM25", False), ("EMBEDDING", True)]
    assert seeded.scalar(text("SELECT count(*) FROM kbli_embeddings")) == 1559
    _run(seeded)
    assert indexes() == rows
    assert seeded.scalar(text("SELECT count(*) FROM kbli_embeddings")) == 1559
