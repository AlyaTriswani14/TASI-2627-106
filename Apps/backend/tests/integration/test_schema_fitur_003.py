"""Skema fitur 003: migrasi 0007–0008, constraint, dan ekstensi `vector` bersyarat (T014).

Rujukan: specs/003-kamus-kbli-dan-benchmark/data-model.md §1–§9; research R1, R2, R18; KT-126,
KT-127, KT-143, KT-147. Hanya aturan basis data; trigger diuji di `test_schema_triggers_003.py`.
"""

import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import db as app_db
from tests.conftest import World, alembic_config
from tests.integration import fitur003_rows as rows

NEW_TABLES = (
    "kbli_entries", "kbli_pdf_checks", "kbli_pdf_check_items", "retrieval_indexes",
    "kbli_embeddings", "dev_manifests", "benchmark_runs", "benchmark_record_results",
    "model_calls",
)
NEW_RULE_KINDS = ("ATURAN_PENGODEAN_KBLI", "GLOSARIUM_P2A", "PADANAN_KLASTER")


def _rejected(session: Session, sql: str, params: dict, constraint: str) -> None:
    with pytest.raises(IntegrityError) as excinfo:
        session.execute(text(sql), params)
        session.flush()
    session.rollback()
    assert excinfo.value.orig.diag.constraint_name == constraint


def _rejected_call(session: Session, constraint: str, fn, *args, **kwargs) -> None:
    with pytest.raises(IntegrityError) as excinfo:
        fn(session, *args, **kwargs)
        session.flush()
    session.rollback()
    assert excinfo.value.orig.diag.constraint_name == constraint


def _tables(session: Session) -> set[str]:
    return set(session.scalars(text(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
    )))


def _vector_state(session: Session) -> tuple[bool, bool]:
    available = bool(session.scalar(text(
        "SELECT count(*) FROM pg_available_extensions WHERE name = 'vector'"
    )))
    installed = bool(session.scalar(text(
        "SELECT count(*) FROM pg_extension WHERE extname = 'vector'"
    )))
    return available, installed


# --- migrasi -----------------------------------------------------------------------------------

def test_downgrade_0006_and_upgrade_head(clean_db: str) -> None:
    config = alembic_config(clean_db)
    command.downgrade(config, "0006_trigger_aturan")
    with app_db.new_session() as session:
        assert not set(NEW_TABLES) & _tables(session)
        kinds = set(session.scalars(text("SELECT kind FROM rule_versions")))
        assert not set(NEW_RULE_KINDS) & kinds
        columns = set(session.scalars(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'reference_versions'"
        )))
        assert "source_sha256" not in columns
    command.upgrade(config, "head")
    with app_db.new_session() as session:
        assert set(NEW_TABLES) <= _tables(session)
        assert session.scalar(text("SELECT version_num FROM alembic_version")) == (
            "0008_trigger_fitur_003"
        )
        active = session.execute(text(
            "SELECT kind, version_label, content, is_example FROM rule_versions "
            "WHERE is_active AND kind IN ('ATURAN_PENGODEAN_KBLI', 'GLOSARIUM_P2A', "
            "'PADANAN_KLASTER') ORDER BY kind"
        )).all()
        assert [(r.kind, r.version_label, r.content, r.is_example) for r in active] == [
            (kind, "menunggu-dokumen-dinas", {"entries": []}, False)
            for kind in sorted(NEW_RULE_KINDS)
        ]


def test_vector_extension_follows_availability(clean_db: str) -> None:
    """R1: migrasi lulus tanpa `vector`; bila tersedia, ekstensi dibuat."""
    with app_db.new_session() as session:
        available, installed = _vector_state(session)
    assert installed == available


def test_embedding_column_is_real_array_not_vector(clean_db: str) -> None:
    with app_db.new_session() as session:
        udt = session.scalar(text(
            "SELECT udt_name FROM information_schema.columns "
            "WHERE table_name = 'kbli_embeddings' AND column_name = 'embedding'"
        ))
    assert udt == "_float4"


# --- reference_versions (§1) -------------------------------------------------------------------

def test_kbli_version_requires_source_fields(db_session: Session) -> None:
    _rejected_call(db_session, "ck_reference_versions_kbli_fields_required",
                   rows.insert_kbli_version, source_sha256=None)
    _rejected_call(db_session, "ck_reference_versions_kbli_fields_required",
                   rows.insert_kbli_version, pdf_match_status=None)


def test_kbli_version_sha_format_and_pdf_status(db_session: Session) -> None:
    _rejected_call(db_session, "ck_reference_versions_source_sha256_format",
                   rows.insert_kbli_version, sha="ABC")
    _rejected_call(db_session, "ck_reference_versions_pdf_match_status_known",
                   rows.insert_kbli_version, pdf_match_status="LAIN")


def test_kbli_version_unique_per_kind_and_sha(db_session: Session) -> None:
    rows.insert_kbli_version(db_session, active=True)
    db_session.commit()
    _rejected_call(db_session, "uq_reference_versions_kind_source_sha256",
                   rows.insert_kbli_version, active=False)


def test_wilayah_version_needs_no_kbli_fields(db_session: Session) -> None:
    db_session.execute(text(
        "INSERT INTO reference_versions (id, kind, version_label, source, is_example, "
        "is_active) VALUES (gen_random_uuid(), 'WILAYAH', 'uji', 'uji', true, true)"
    ))
    db_session.flush()


# --- kbli_entries (§2) -------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("level", "code"),
    [("KATEGORI", "W"), ("KATEGORI", "a"), ("GOLONGAN_POKOK", "1"), ("GOLONGAN", "01A"),
     ("SUBGOLONGAN", "01111"), ("KELOMPOK", "1111")],
)
def test_entry_code_format_per_level(db_session: Session, level: str, code: str) -> None:
    version_id = rows.insert_kbli_version(db_session)
    _rejected_call(db_session, "ck_kbli_entries_code_format", rows.insert_entry, version_id,
                   level, code, None if level == "KATEGORI" else "A")


def test_entry_level_known_and_page_digits(db_session: Session) -> None:
    version_id = rows.insert_kbli_version(db_session)
    _rejected_call(db_session, "ck_kbli_entries_level_known", rows.insert_entry, version_id,
                   "SEKSI", "A", None)
    version_id = rows.insert_kbli_version(db_session)
    _rejected_call(db_session, "ck_kbli_entries_page_digits", rows.insert_entry, version_id,
                   "KATEGORI", "A", None, page="12a")


def test_entry_parent_only_null_for_category(db_session: Session) -> None:
    version_id = rows.insert_kbli_version(db_session)
    _rejected_call(db_session, "ck_kbli_entries_parent_required", rows.insert_entry,
                   version_id, "GOLONGAN_POKOK", "01", None)


def test_entry_unique_per_version(db_session: Session) -> None:
    version_id = rows.insert_kbli_version(db_session)
    rows.insert_entry(db_session, version_id, "KATEGORI", "A", None)
    _rejected_call(db_session, "uq_kbli_entries_version_id_code", rows.insert_entry,
                   version_id, "KATEGORI", "A", None)


def test_entry_parent_fk_is_deferred(db_session: Session) -> None:
    version_id = rows.insert_kbli_version(db_session)
    # Anak lebih dulu, induk kemudian: lolos karena FK diperiksa saat commit.
    rows.insert_entry(db_session, version_id, "GOLONGAN_POKOK", "01", "A")
    rows.insert_entry(db_session, version_id, "KATEGORI", "A", None)
    db_session.commit()
    rows.insert_entry(db_session, version_id, "GOLONGAN_POKOK", "02", "B")
    with pytest.raises(IntegrityError) as excinfo:
        db_session.commit()
    db_session.rollback()
    assert excinfo.value.orig.diag.constraint_name == "fk_kbli_entries_parent"


# --- retrieval_indexes dan kbli_embeddings (§4) ------------------------------------------------

@pytest.mark.parametrize("dim", [255, 257, 0])
def test_embedding_dimension_fixed_256(db_session: Session, dim: int) -> None:
    version_id = rows.insert_kbli_version(db_session)
    entries = rows.insert_chain(db_session, version_id)
    index_id = rows.insert_index(db_session, version_id)
    rows.insert_embedding(db_session, index_id, entries["A"], dim=256)
    db_session.flush()
    _rejected_call(db_session, "ck_kbli_embeddings_embedding_dim", rows.insert_embedding,
                   index_id, entries["01"], dim)


def test_embedding_index_requires_model_name_and_version(db_session: Session) -> None:
    version_id = rows.insert_kbli_version(db_session)
    _rejected_call(db_session, "ck_retrieval_indexes_embedding_model_required",
                   rows.insert_index, version_id, model_name=None)
    version_id = rows.insert_kbli_version(db_session)
    _rejected_call(db_session, "ck_retrieval_indexes_embedding_model_required",
                   rows.insert_index, version_id, model_version=None)
    version_id = rows.insert_kbli_version(db_session)
    rows.insert_index(db_session, version_id, kind="BM25", model_name=None, model_version=None)
    db_session.flush()


def test_index_unique_per_content(db_session: Session) -> None:
    version_id = rows.insert_kbli_version(db_session)
    rows.insert_index(db_session, version_id, kind="BM25", model_name=None, model_version=None)
    _rejected_call(
        db_session, "uq_retrieval_indexes_content",
        rows.insert_index, version_id, kind="BM25", model_name=None, model_version=None,
    )


# --- model_calls (§9) --------------------------------------------------------------------------

@pytest.fixture
def run_id(world: World) -> uuid.UUID:
    manifest_id = rows.insert_manifest(world.session, world.users.staf.id)
    run = rows.insert_run(world.session, world.users.staf.id, manifest_id)
    world.session.commit()
    return run


def test_model_call_token_and_cost_reasons(world: World, run_id: uuid.UUID) -> None:
    s = world.session
    _rejected_call(s, "ck_model_calls_token_null_reason", rows.insert_call, run_id,
                   token_null_reason=None)
    _rejected_call(s, "ck_model_calls_cost_null_reason", rows.insert_call, run_id,
                   cost_null_reason=None)
    _rejected_call(s, "ck_model_calls_cache_not_used", rows.insert_call, run_id,
                   cache_used=True)
    rows.insert_call(s, run_id, tokens_in=10, tokens_out=5, token_null_reason=None)
    s.flush()


# --- benchmark_runs (§7) -----------------------------------------------------------------------

def test_only_one_running_benchmark(world: World) -> None:
    s = world.session
    manifest_id = rows.insert_manifest(s, world.users.staf.id)
    rows.insert_run(s, world.users.staf.id, manifest_id, status="BERJALAN")
    rows.insert_run(s, world.users.staf.id, manifest_id, status="ANTRE")
    s.flush()
    _rejected_call(s, "uq_benchmark_runs_single_running", rows.insert_run,
                   world.users.staf.id, manifest_id, status="BERJALAN")


def test_run_status_known(world: World) -> None:
    s = world.session
    manifest_id = rows.insert_manifest(s, world.users.staf.id)
    _rejected_call(s, "ck_benchmark_runs_status_known", rows.insert_run, world.users.staf.id,
                   manifest_id, status="LAIN")


# --- dev_manifests (§6) ------------------------------------------------------------------------

def test_single_active_test_id_list(world: World) -> None:
    s = world.session
    user = world.users.staf.id
    rows.insert_manifest(s, user, kind="DAFTAR_ID_UJI", filename="daftar_a.json")
    rows.insert_manifest(s, user, kind="DAFTAR_ID_UJI", filename="daftar_b.json", active=False)
    # Beberapa manifest PENGEMBANGAN aktif boleh.
    rows.insert_manifest(s, user, filename="dev_a.json")
    rows.insert_manifest(s, user, filename="dev_b.json")
    s.flush()
    _rejected_call(s, "uq_dev_manifests_active_test_list", rows.insert_manifest, user,
                   kind="DAFTAR_ID_UJI", filename="daftar_c.json")


@pytest.mark.parametrize(
    "filename", ["../rahasia.json", "C:\\data\\x.json", "manifest.xlsx", "ada spasi.json", ".json"]
)
def test_manifest_filename_format(world: World, filename: str) -> None:
    _rejected_call(world.session, "ck_dev_manifests_filename_format", rows.insert_manifest,
                   world.users.staf.id, filename=filename)


def test_manifest_dataset_label_per_kind(world: World) -> None:
    s = world.session
    _rejected_call(s, "ck_dev_manifests_dataset_label_known", rows.insert_manifest,
                   world.users.staf.id, dataset_label="RESMI")
    _rejected_call(s, "ck_dev_manifests_dataset_label_known", rows.insert_manifest,
                   world.users.staf.id, kind="DAFTAR_ID_UJI", dataset_label="GOLD_STANDARD")


# --- benchmark_record_results (§8) -------------------------------------------------------------

def test_result_unique_per_run_config_record(world: World, run_id: uuid.UUID) -> None:
    s = world.session
    rows.insert_result(s, run_id)
    rows.insert_result(s, run_id, config_key="P1|k=10|RRF")
    s.flush()
    _rejected_call(s, "uq_benchmark_record_results_run_id_config_key_record_id",
                   rows.insert_result, run_id)
