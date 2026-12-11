"""Skema fitur 002: migrasi 0004–0006, cek, trigger, data awal aturan (T008; data-model.md).

Hanya aturan basis data. Perilaku layanan impor diuji di `test_import_*.py`.
"""

import uuid

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app import db as app_db
from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.duplicates import DuplicateReview, DuplicateStaffMarking
from app.models.imports import ImportBatch, ImportRow, ImportSourceFile
from app.models.rules import RuleVersion
from app.services.quality.identity_keys import identity_key
from app.services.quality.rules import canonical_sha256, load_active_rule
from tests.conftest import DISTRICT_1, VILLAGE_A, World, alembic_config

SHA = "a" * 64


def _rejected_by(session: Session, obj: object, constraint: str) -> None:
    session.add(obj)
    with pytest.raises(IntegrityError) as excinfo:
        session.flush()
    session.rollback()
    assert excinfo.value.orig.diag.constraint_name == constraint


def _trigger_rejects(session: Session, sql: str, params: dict, fragment: str) -> None:
    with pytest.raises(DBAPIError) as excinfo:
        session.execute(text(sql), params)
        session.flush()
    session.rollback()
    assert fragment in str(excinfo.value.orig)


def _batch(world: World, **overrides: object) -> ImportBatch:
    values: dict = {
        "status": "PRATINJAU",
        "file_name": "contoh-sintetis.xlsx",
        "file_sha256": SHA,
        "file_size": 1024,
        "sheets": [{"name": "Data", "hidden": False, "row_count": 3}],
        "sheet_name": "Data",
        "header_row": 1,
        "summary": {},
        "uploaded_by": world.users.staf.id,
    }
    values.update(overrides)
    return ImportBatch(**values)


@pytest.fixture
def stored_batch(world: World) -> ImportBatch:
    batch = _batch(world)
    world.session.add(batch)
    world.session.flush()
    world.session.add(ImportSourceFile(batch_id=batch.id, content=b"PK\x03\x04", sha256=SHA,
                                       size=1024))
    world.session.add(
        ImportRow(
            batch_id=batch.id,
            row_number=2,
            source_cells={"A": {"t": "s", "v": "Pengusaha Contoh 1"}},
            mapped_values={},
            status="VALID",
        )
    )
    world.session.commit()
    return batch


def _confirm(world: World, batch: ImportBatch) -> None:
    world.session.execute(
        text(
            "UPDATE import_batches SET status = 'DIKONFIRMASI', committed_by = :u, "
            "committed_at = now(), created_count = 0 WHERE id = :id"
        ),
        {"u": world.users.staf.id, "id": batch.id},
    )
    world.session.commit()


# --- Migrasi --------------------------------------------------------------------------------


def test_downgrade_to_0003_and_upgrade_backfills_keys(clean_db: str) -> None:
    config = alembic_config(clean_db)
    app_db.get_engine().dispose()
    command.downgrade(config, "0003_penjelasan_duplikat")
    engine = create_engine(clean_db, hide_parameters=True)
    business_id = uuid.uuid4()
    try:
        with engine.begin() as conn:
            version_id = uuid.uuid4()
            conn.execute(
                text(
                    "INSERT INTO reference_versions (id, kind, version_label, source, "
                    "is_example, is_active) VALUES (:id, 'WILAYAH', 'uji', 'uji', true, true)"
                ),
                {"id": version_id},
            )
            conn.execute(
                text("INSERT INTO districts VALUES (:c, 'Kecamatan Uji', :v)"),
                {"c": DISTRICT_1, "v": version_id},
            )
            conn.execute(
                text("INSERT INTO villages VALUES (:c, :d, 'Desa Uji', :v)"),
                {"c": VILLAGE_A, "d": DISTRICT_1, "v": version_id},
            )
            conn.execute(
                text(
                    "INSERT INTO businesses (id, district_code, village_code, business_type_raw,"
                    " data_origin) VALUES (:id, :d, :v, 'Tenun  Ulos.', 'DATA_AWAL_SINTETIS')"
                ),
                {"id": business_id, "d": DISTRICT_1, "v": VILLAGE_A},
            )
            conn.execute(
                text(
                    "INSERT INTO business_identity (business_id, owner_name) "
                    "VALUES (:id, 'PENGUSAHA Contoh, 01')"
                ),
                {"id": business_id},
            )
        command.upgrade(config, "head")
        with engine.connect() as conn:
            type_key = conn.scalar(
                text("SELECT business_type_key FROM businesses WHERE id = :id"),
                {"id": business_id},
            )
            owner_key = conn.scalar(
                text("SELECT owner_name_key FROM business_identity WHERE business_id = :id"),
                {"id": business_id},
            )
            head = conn.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        engine.dispose()
    assert type_key == identity_key("Tenun  Ulos.") == "tenunulos"
    assert owner_key == identity_key("PENGUSAHA Contoh, 01") == "pengusahacontoh01"
    # Head ditentukan skrip migrasi (fitur 003 menambah 0007–0008), bukan nama revisi tetap.
    assert head == ScriptDirectory.from_config(config).get_current_head()


# --- rule_versions --------------------------------------------------------------------------


def test_seeded_rules_active_with_matching_checksum(db_session: Session) -> None:
    # Hanya dua jenis fitur 002; tiga aturan dinas fitur 003 diuji di test_schema_fitur_003.py.
    rows = (
        db_session.query(RuleVersion)
        .filter(RuleVersion.kind.in_(("SKALA_USAHA", "NORMALISASI_MODAL")))
        .order_by(RuleVersion.kind)
        .all()
    )
    assert [(r.kind, r.version_label, r.is_active) for r in rows] == [
        ("NORMALISASI_MODAL", "modal-v1", True),
        ("SKALA_USAHA", "pp7-2021-v1", True),
    ]
    for rule in rows:
        assert rule.content_sha256 == canonical_sha256(rule.content)
        assert len(rule.content_sha256) == 64
    scale = load_active_rule(db_session, "SKALA_USAHA")
    assert scale.content["single_policy"] == {"status": "BELUM_AKTIF", "decision_reference": None}
    assert scale.content["capital_upper_bounds"] == {
        "MIKRO": 1_000_000_000, "KECIL": 5_000_000_000, "MENENGAH": 10_000_000_000
    }
    assert scale.is_example is True
    assert load_active_rule(db_session, "NORMALISASI_MODAL").version_label == "modal-v1"


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE rule_versions SET content = '{}'::jsonb WHERE kind = 'SKALA_USAHA'",
        "UPDATE rule_versions SET version_label = 'lain' WHERE kind = 'SKALA_USAHA'",
        "UPDATE rule_versions SET content_sha256 = repeat('b', 64) WHERE kind = 'SKALA_USAHA'",
        "DELETE FROM rule_versions WHERE kind = 'SKALA_USAHA'",
    ],
)
def test_rule_versions_immutable_except_is_active(db_session: Session, sql: str) -> None:
    _trigger_rejects(db_session, sql, {}, "rule_versions")


def test_rule_versions_is_active_may_change(db_session: Session) -> None:
    db_session.execute(
        text("UPDATE rule_versions SET is_active = false WHERE kind = 'SKALA_USAHA'")
    )
    db_session.flush()
    assert db_session.scalar(
        text("SELECT is_active FROM rule_versions WHERE kind = 'SKALA_USAHA'")
    ) is False
    db_session.rollback()


# --- Snapshot impor -------------------------------------------------------------------------


def test_source_file_update_always_rejected(world: World, stored_batch: ImportBatch) -> None:
    _trigger_rejects(
        world.session,
        "UPDATE import_source_files SET size = 1 WHERE batch_id = :id",
        {"id": stored_batch.id},
        "import_source_files",
    )


def test_source_cells_update_rejected_other_columns_allowed(
    world: World, stored_batch: ImportBatch
) -> None:
    _trigger_rejects(
        world.session,
        "UPDATE import_rows SET source_cells = '{}'::jsonb WHERE batch_id = :id",
        {"id": stored_batch.id},
        "source_cells",
    )
    world.session.execute(
        text("UPDATE import_rows SET status = 'BERMASALAH' WHERE batch_id = :id"),
        {"id": stored_batch.id},
    )
    world.session.commit()


@pytest.mark.parametrize(
    ("sql", "fragment"),
    [
        ("DELETE FROM import_source_files WHERE batch_id = :id", "import_source_files"),
        ("DELETE FROM import_rows WHERE batch_id = :id", "import_rows"),
        ("UPDATE import_rows SET status = 'BERMASALAH' WHERE batch_id = :id", "import_rows"),
        ("UPDATE import_batches SET summary = '{}'::jsonb WHERE id = :id", "import_batches"),
        ("DELETE FROM import_batches WHERE id = :id", "import_batches"),
    ],
)
def test_confirmed_batch_snapshot_cannot_change(
    world: World, stored_batch: ImportBatch, sql: str, fragment: str
) -> None:
    _confirm(world, stored_batch)
    _trigger_rejects(world.session, sql, {"id": stored_batch.id}, fragment)


def test_unconfirmed_batch_rows_and_file_may_be_deleted(
    world: World, stored_batch: ImportBatch
) -> None:
    world.session.execute(text("DELETE FROM import_rows WHERE batch_id = :id"),
                          {"id": stored_batch.id})
    world.session.execute(text("DELETE FROM import_source_files WHERE batch_id = :id"),
                          {"id": stored_batch.id})
    world.session.commit()


def test_batch_check_constraints(world: World) -> None:
    _rejected_by(world.session, _batch(world, status="LAIN"), "ck_import_batches_status_known")
    _rejected_by(world.session, _batch(world, file_size=10_485_761),
                 "ck_import_batches_file_size_limit")
    _rejected_by(world.session, _batch(world, sheet_name=None), "ck_import_batches_sheet_required")
    _rejected_by(world.session, _batch(world, status="DIKONFIRMASI"),
                 "ck_import_batches_committed_consistent")


def test_reimport_and_duplicate_decision_need_reason(
    world: World, stored_batch: ImportBatch
) -> None:
    _rejected_by(world.session, _batch(world, previous_batch_id=stored_batch.id),
                 "ck_import_batches_reimport_consistent")
    _rejected_by(
        world.session,
        ImportRow(batch_id=stored_batch.id, row_number=3, source_cells={}, mapped_values={},
                  status="VALID", duplicate_decision="IMPOR_TERPISAH"),
        "ck_import_rows_duplicate_decision_consistent",
    )


# --- Pasangan duplikat ----------------------------------------------------------------------


@pytest.fixture
def review(world: World) -> DuplicateReview:
    other = world.add_business(VILLAGE_A, DISTRICT_1, world.users.operator_a,
                               nik="0999010101900001")
    item = DuplicateReview(
        business_id=other.id,
        candidate_business_id=world.businesses.a.id,
        match_reasons=["NIK_SAMA"],
        decision="LANJUT",
        explanation="Usaha berbeda milik pengusaha yang sama.",
        decided_by=world.users.operator_a.id,
        business_revision=1,
    )
    world.session.add(item)
    world.session.commit()
    return item


def test_existing_review_defaults(world: World, review: DuplicateReview) -> None:
    world.session.refresh(review)
    assert review.source == "FORMULIR"
    assert review.staff_status == "BELUM_DITINJAU"
    assert review.staff_status_version == 0


def test_staff_markings_append_only(world: World, review: DuplicateReview) -> None:
    world.session.add(
        DuplicateStaffMarking(
            duplicate_review_id=review.id,
            version=1,
            status="USAHA_BERBEDA",
            reason="PEMILIK_ATAU_JENIS_BERBEDA",
            decided_by=world.users.staf.id,
        )
    )
    world.session.commit()
    for sql in ("UPDATE duplicate_staff_markings SET reason = 'KONFIRMASI_LAPANGAN'",
                "DELETE FROM duplicate_staff_markings"):
        _trigger_rejects(world.session, sql, {}, "append-only")


def test_staff_marking_reason_must_match_status(world: World, review: DuplicateReview) -> None:
    _rejected_by(
        world.session,
        DuplicateStaffMarking(
            duplicate_review_id=review.id,
            version=1,
            status="BELUM_PASTI",
            reason="NIK_DAN_USAHA_SAMA",
            decided_by=world.users.staf.id,
        ),
        "ck_duplicate_staff_markings_reason_matches_status",
    )


def test_form_review_still_requires_explanation(world: World) -> None:
    other = world.add_business(VILLAGE_A, DISTRICT_1, world.users.operator_a)
    world.session.commit()
    _rejected_by(
        world.session,
        DuplicateReview(
            business_id=other.id,
            candidate_business_id=world.businesses.a.id,
            match_reasons=["NIK_SAMA"],
            decision="LANJUT",
            explanation=None,
            decided_by=world.users.operator_a.id,
            business_revision=1,
        ),
        "ck_duplicate_reviews_explanation_required",
    )


def test_import_review_requires_continue_reason(world: World, stored_batch: ImportBatch) -> None:
    other = world.add_business(VILLAGE_A, DISTRICT_1, world.users.operator_a)
    world.session.commit()
    row_id = world.session.scalar(text("SELECT id FROM import_rows LIMIT 1"))

    def make(**extra: object) -> DuplicateReview:
        return DuplicateReview(
            business_id=other.id,
            candidate_business_id=world.businesses.a.id,
            match_reasons=["NAMA_JENIS_SAMA"],
            decision="LANJUT",
            explanation=None,
            decided_by=world.users.staf.id,
            business_revision=1,
            source="IMPOR",
            import_row_id=row_id,
            **extra,
        )

    _rejected_by(world.session, make(), "ck_duplicate_reviews_explanation_required")
    world.session.add(make(continue_reason="PERLU_PENINJAUAN_STAF"))
    world.session.commit()


# --- businesses dan audit -------------------------------------------------------------------


def _business(world: World, **overrides: object) -> Business:
    values: dict = {
        "district_code": DISTRICT_1,
        "village_code": VILLAGE_A,
        "data_origin": "ISIAN_FORMULIR",
        "created_by": world.users.operator_a.id,
    }
    values.update(overrides)
    return Business(**values)


def test_import_origin_requires_import_row(world: World) -> None:
    _rejected_by(world.session, _business(world, data_origin="IMPOR"),
                 "ck_businesses_import_origin_consistent")


def test_scale_reason_required_when_undetermined(world: World) -> None:
    _rejected_by(
        world.session,
        _business(world, scale_by_capital="BELUM_DAPAT_DITENTUKAN"),
        "ck_businesses_scale_by_capital_reason",
    )
    _rejected_by(
        world.session,
        _business(world, scale_by_sales="MIKRO", scale_by_sales_reason="KISARAN_KOSONG"),
        "ck_businesses_scale_by_sales_reason",
    )


def test_capital_origin_closed_list(world: World) -> None:
    _rejected_by(world.session, _business(world, capital_origin="TEBAKAN"),
                 "ck_businesses_capital_origin_known")


def test_import_audit_event_must_target_batch(world: World, stored_batch: ImportBatch) -> None:
    base = {
        "action": "IMPORT_UPLOADED",
        "actor_kind": "PENGGUNA",
        "actor_user_id": world.users.staf.id,
        "changes": [],
        "reason": None,
    }
    _rejected_by(
        world.session,
        AuditEvent(**base, business_id=world.businesses.a.id, import_batch_id=stored_batch.id),
        "ck_audit_events_target_matches_action",
    )
    _rejected_by(world.session, AuditEvent(**base), "ck_audit_events_target_matches_action")
    world.session.add(AuditEvent(**base, import_batch_id=stored_batch.id))
    world.session.commit()


def test_business_audit_event_still_requires_business(world: World) -> None:
    _rejected_by(
        world.session,
        AuditEvent(
            action="BUSINESS_CREATED",
            actor_kind="PENGGUNA",
            actor_user_id=world.users.staf.id,
            revision_after=1,
            changes=[],
            reason="IMPOR_DATA",
        ),
        "ck_audit_events_target_matches_action",
    )


def test_migration_reason_check_matches_model() -> None:
    """Cek alasan di migrasi 0005 sama dengan `REASONS_BY_ACTION` model (satu sumber, KT-36)."""
    import importlib.util
    from pathlib import Path

    from app.models.audit import _reason_check_sql

    path = (Path(__file__).resolve().parents[2] / "migrations" / "versions"
            / "0005_skema_fitur_002.py")
    spec = importlib.util.spec_from_file_location("migration_0005", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.AUDIT_REASON_CHECK == _reason_check_sql()
