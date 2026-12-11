"""Trigger ketidakberubahan fitur 003 (T015; research R17, KT-142; data-model §1, §6, §7).

TRUNCATE (dipakai uji dan `seed --reset`) tidak memicu trigger baris.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tests.conftest import World
from tests.integration import fitur003_rows as rows


@pytest.fixture
def chain(world: World) -> rows.Chain:
    return rows.build_chain(world.session, world.users.staf.id)


def _rejects(session: Session, sql: str, params: dict, fragment: str) -> None:
    with pytest.raises(DBAPIError) as excinfo:
        session.execute(text(sql), params)
        session.flush()
    session.rollback()
    assert fragment in str(excinfo.value.orig)


def _allowed(session: Session, sql: str, params: dict) -> None:
    session.execute(text(sql), params)
    session.commit()


APPEND_ONLY = [
    ("kbli_entries", "UPDATE kbli_entries SET title = 'judul lain' WHERE version_id = :v"),
    ("kbli_entries", "DELETE FROM kbli_entries WHERE version_id = :v AND code = '01111'"),
    ("kbli_embeddings", "UPDATE kbli_embeddings SET embedding = embedding WHERE index_id = :i"),
    ("kbli_embeddings", "DELETE FROM kbli_embeddings WHERE index_id = :i"),
    ("kbli_pdf_checks", "UPDATE kbli_pdf_checks SET result = 'SESUAI' WHERE id = :c"),
    ("kbli_pdf_checks", "DELETE FROM kbli_pdf_checks WHERE id = :c"),
    ("kbli_pdf_check_items", "UPDATE kbli_pdf_check_items SET note = 'x' WHERE check_id = :c"),
    ("kbli_pdf_check_items", "DELETE FROM kbli_pdf_check_items WHERE check_id = :c"),
    ("model_calls", "UPDATE model_calls SET duration_ms = 1 WHERE id = :call"),
    ("model_calls", "DELETE FROM model_calls WHERE id = :call"),
    ("benchmark_record_results",
     "UPDATE benchmark_record_results SET is_abstain = true WHERE id = :res"),
    ("benchmark_record_results", "DELETE FROM benchmark_record_results WHERE id = :res"),
]


def _params(chain: rows.Chain) -> dict:
    return {"v": chain.version_id, "i": chain.index_id, "c": chain.check_id,
            "call": chain.call_id, "res": chain.result_id, "m": chain.manifest_id,
            "r": chain.run_id}


@pytest.mark.parametrize(("table", "sql"), APPEND_ONLY)
def test_append_only_tables(world: World, chain: rows.Chain, table: str, sql: str) -> None:
    _rejects(world.session, sql, _params(chain), f"Tabel {table} bersifat append-only")


# --- dev_manifests ------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE dev_manifests SET sha256 = repeat('c', 64) WHERE id = :m",
        "UPDATE dev_manifests SET filename = 'lain.json' WHERE id = :m",
        "UPDATE dev_manifests SET warnings = '[\"X\"]'::jsonb WHERE id = :m",
        "DELETE FROM dev_manifests WHERE id = :m",
    ],
)
def test_dev_manifest_frozen_except_is_active(world: World, chain: rows.Chain, sql: str) -> None:
    _rejects(world.session, sql, _params(chain), "dev_manifests")


def test_dev_manifest_is_active_may_change(world: World, chain: rows.Chain) -> None:
    _allowed(world.session, "UPDATE dev_manifests SET is_active = false WHERE id = :m",
             _params(chain))


# --- benchmark_runs -----------------------------------------------------------------------------

FROZEN_RUN_SQL = [
    "UPDATE benchmark_runs SET config = '{}'::jsonb WHERE id = :r",
    "UPDATE benchmark_runs SET config_sha256 = repeat('c', 64) WHERE id = :r",
    "UPDATE benchmark_runs SET manifest_sha256 = repeat('c', 64) WHERE id = :r",
    "UPDATE benchmark_runs SET run_manifest = '{\"x\": 1}'::jsonb WHERE id = :r",
    "UPDATE benchmark_runs SET mode = 'research' WHERE id = :r",
    "UPDATE benchmark_runs SET created_at = now() - interval '1 day' WHERE id = :r",
    "UPDATE benchmark_runs SET created_by = NULL WHERE id = :r",
    "UPDATE benchmark_runs SET is_simulated = false WHERE id = :r",
    "DELETE FROM benchmark_runs WHERE id = :r",
]


@pytest.mark.parametrize("sql", FROZEN_RUN_SQL)
def test_run_config_frozen_since_insert(world: World, chain: rows.Chain, sql: str) -> None:
    _rejects(world.session, sql, _params(chain), "benchmark_runs")


def test_run_progress_may_change_until_final(world: World, chain: rows.Chain) -> None:
    s = world.session
    p = _params(chain)
    _allowed(s, "UPDATE benchmark_runs SET status = 'BERJALAN', started_at = now() "
                "WHERE id = :r", p)
    _allowed(s, "UPDATE benchmark_runs SET progress_done = 5 WHERE id = :r", p)
    _allowed(s, "UPDATE benchmark_runs SET status = 'SELESAI', progress_done = 10, "
                "finished_at = now(), summary = '{\"B0\": {}}'::jsonb WHERE id = :r", p)
    for sql in (
        "UPDATE benchmark_runs SET progress_done = 9 WHERE id = :r",
        "UPDATE benchmark_runs SET status = 'GAGAL' WHERE id = :r",
        "UPDATE benchmark_runs SET summary = NULL WHERE id = :r",
    ):
        _rejects(s, sql, p, "benchmark_runs")


@pytest.mark.parametrize("final_status", ["DITOLAK", "GAGAL"])
def test_final_runs_reject_all_changes(world: World, final_status: str) -> None:
    s = world.session
    manifest_id = rows.insert_manifest(s, world.users.staf.id)
    run_id = rows.insert_run(s, world.users.staf.id, manifest_id, status=final_status)
    s.commit()
    _rejects(s, "UPDATE benchmark_runs SET status = 'ANTRE' WHERE id = :r", {"r": run_id},
             "benchmark_runs")


# --- reference_versions -------------------------------------------------------------------------

@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE reference_versions SET source_sha256 = repeat('c', 64) WHERE id = :v",
        "UPDATE reference_versions SET version_label = 'lain' WHERE id = :v",
        "UPDATE reference_versions SET entry_counts = '{}'::jsonb WHERE id = :v",
        "UPDATE reference_versions SET loaded_at = now() - interval '1 day' WHERE id = :v",
        "DELETE FROM reference_versions WHERE id = :v",
    ],
)
def test_reference_version_frozen_columns(world: World, chain: rows.Chain, sql: str) -> None:
    _rejects(world.session, sql, _params(chain), "reference_versions")


def test_reference_version_active_and_pdf_match_may_change_forward(
    world: World, chain: rows.Chain
) -> None:
    s = world.session
    p = {**_params(chain), "u": world.users.staf.id}
    _allowed(s, "UPDATE reference_versions SET is_active = false WHERE id = :v", p)
    _allowed(s, "UPDATE reference_versions SET pdf_match_status = 'DICOCOKKAN', "
                "pdf_matched_at = now(), pdf_matched_by = :u WHERE id = :v", p)
    # Tidak ada jalan kembali ke BELUM_DICOCOKKAN, dan jejak pencocokan tidak dapat diganti.
    _rejects(s, "UPDATE reference_versions SET pdf_match_status = 'BELUM_DICOCOKKAN', "
                "pdf_matched_at = NULL, pdf_matched_by = NULL WHERE id = :v", p,
             "reference_versions")
    _rejects(s, "UPDATE reference_versions SET pdf_matched_at = now() - interval '1 day' "
                "WHERE id = :v", p, "reference_versions")


def test_wilayah_version_is_active_still_may_change(world: World) -> None:
    _allowed(world.session,
             "UPDATE reference_versions SET is_active = false WHERE kind = 'WILAYAH'", {})


# --- rule_versions (trigger 0006 tetap berlaku untuk jenis baru) -------------------------------

@pytest.mark.parametrize("kind", ["ATURAN_PENGODEAN_KBLI", "GLOSARIUM_P2A", "PADANAN_KLASTER"])
def test_rule_versions_guard_applies_to_new_kinds(db_session: Session, kind: str) -> None:
    _rejects(db_session,
             "UPDATE rule_versions SET content = '{\"entries\": [1]}'::jsonb WHERE kind = :k",
             {"k": kind}, "rule_versions")
    _rejects(db_session, "DELETE FROM rule_versions WHERE kind = :k", {"k": kind},
             "rule_versions")
