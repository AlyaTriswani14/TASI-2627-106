"""Pembuat baris sintetis fitur 003 lewat SQL mentah untuk uji skema dan trigger (T014–T015).

SQL mentah dipakai agar uji skema tidak bergantung pada model ORM. Semua nilai sintetis; tidak ada
isi kamus resmi atau data dinas.
"""

import json
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

SHA_A = "a" * 64
SHA_B = "b" * 64
COUNTS = {"KATEGORI": 1, "GOLONGAN_POKOK": 1, "GOLONGAN": 1, "SUBGOLONGAN": 1, "KELOMPOK": 1}
# Rantai lima tingkat sintetis: (level, kode, induk).
CHAIN = (
    ("KATEGORI", "A", None),
    ("GOLONGAN_POKOK", "01", "A"),
    ("GOLONGAN", "011", "01"),
    ("SUBGOLONGAN", "0111", "011"),
    ("KELOMPOK", "01111", "0111"),
)


def insert_kbli_version(session: Session, *, sha: str = SHA_A, active: bool = True,
                        **overrides: object) -> uuid.UUID:
    values: dict = {
        "id": uuid.uuid4(),
        "kind": "KBLI",
        "version_label": "KBLI 2025 (uji)",
        "source": "fixture uji sintetis",
        "is_example": False,
        "is_active": active,
        "source_filename": "kamus_uji.xlsx",
        "source_sha256": sha,
        "publication": "publikasi uji sintetis",
        "entry_counts": json.dumps(COUNTS),
        "pdf_match_status": "BELUM_DICOCOKKAN",
    }
    values.update(overrides)
    session.execute(
        text(
            "INSERT INTO reference_versions (id, kind, version_label, source, is_example, "
            "is_active, source_filename, source_sha256, publication, entry_counts, "
            "pdf_match_status) VALUES (:id, :kind, :version_label, :source, :is_example, "
            ":is_active, :source_filename, :source_sha256, :publication, "
            "CAST(:entry_counts AS jsonb), :pdf_match_status)"
        ),
        values,
    )
    return values["id"]


def insert_entry(session: Session, version_id: uuid.UUID, level: str, code: str,
                 parent: str | None, *, category: str = "A", row: int = 8,
                 page: str = "231") -> uuid.UUID:
    entry_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO kbli_entries (id, version_id, level, code, title, description, "
            "parent_code, category_code, book_page, pdf_page, source_sheet, source_row) VALUES "
            "(:id, :v, :level, :code, :title, 'uraian uji sintetis', :parent, :cat, :page, "
            ":page, 'Sheet Uji', :row)"
        ),
        {"id": entry_id, "v": version_id, "level": level, "code": code,
         "title": f"Judul uji {code}", "parent": parent, "cat": category, "page": page,
         "row": row},
    )
    return entry_id


def insert_chain(session: Session, version_id: uuid.UUID) -> dict[str, uuid.UUID]:
    return {
        code: insert_entry(session, version_id, level, code, parent, row=8 + i)
        for i, (level, code, parent) in enumerate(CHAIN)
    }


def insert_index(session: Session, version_id: uuid.UUID, *, kind: str = "EMBEDDING",
                 model_name: str | None = "simulasi-hash-v1",
                 model_version: str | None = "1", sha: str = SHA_A) -> uuid.UUID:
    index_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO retrieval_indexes (id, kind, kbli_version_id, normalizer_version, "
            "params, indexed_text_sha256, content_sha256, embedding_model_name, "
            "embedding_model_version, is_simulated) VALUES (:id, :kind, :v, 'teks-v1', "
            "CAST(:params AS jsonb), :sha, :sha, :mn, :mv, true)"
        ),
        {"id": index_id, "kind": kind, "v": version_id, "sha": sha, "mn": model_name,
         "mv": model_version,
         "params": json.dumps({"dim": 256} if kind == "EMBEDDING" else {"k1": 1.2, "b": 0.75})},
    )
    return index_id


def insert_embedding(session: Session, index_id: uuid.UUID, entry_id: uuid.UUID,
                     dim: int = 256) -> None:
    session.execute(
        text(
            "INSERT INTO kbli_embeddings (index_id, entry_id, embedding) "
            "VALUES (:i, :e, CAST(:emb AS real[]))"
        ),
        {"i": index_id, "e": entry_id, "emb": "{" + ",".join(["0.5"] * dim) + "}"},
    )


def insert_manifest(session: Session, user_id: uuid.UUID, *, kind: str = "PENGEMBANGAN",
                    filename: str = "manifest_uji.json", active: bool = True,
                    dataset_label: str = "SINTETIS") -> uuid.UUID:
    manifest_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO dev_manifests (id, kind, filename, directory_key, sha256, record_count, "
            "dataset_label, labels_available, warnings, registered_by, is_active) VALUES "
            "(:id, :kind, :fn, 'synthetic', :sha, 100, :label, :labels, '[]'::jsonb, :u, :act)"
        ),
        {"id": manifest_id, "kind": kind, "fn": filename, "sha": SHA_A, "label": dataset_label,
         "labels": True if kind == "PENGEMBANGAN" else None, "u": user_id, "act": active},
    )
    return manifest_id


def insert_run(session: Session, user_id: uuid.UUID, manifest_id: uuid.UUID, *,
               status: str = "ANTRE") -> uuid.UUID:
    run_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO benchmark_runs (id, status, mode, config, config_sha256, manifest_id, "
            "manifest_sha256, run_manifest, is_simulated, simulation_label, rejection_reasons, "
            "progress_done, progress_total, created_by, idempotency_key) VALUES "
            "(:id, :status, 'development', '{\"conditions\": [\"B0\"]}'::jsonb, :sha, :m, :sha, "
            "'{}'::jsonb, true, 'simulasi/sintetis — bukan hasil penelitian', CAST(:reasons AS "
            "jsonb), 0, 10, :u, :key)"
        ),
        {"id": run_id, "status": status, "sha": SHA_A, "m": manifest_id, "u": user_id,
         "key": uuid.uuid4(),
         "reasons": json.dumps(
             [{"code": "UJI", "message": "ditolak uji"}] if status == "DITOLAK" else []
         )},
    )
    return run_id


def insert_result(session: Session, run_id: uuid.UUID, record_id: str = "DEV-0001",
                  config_key: str = "B0|k=10|RRF") -> uuid.UUID:
    result_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO benchmark_record_results (id, run_id, config_key, record_id, payload, "
            "masking_counts, retrieval_status, candidates, raw_output_masking_counts, "
            "violations, is_abstain) VALUES (:id, :r, :ck, :rec, '{}'::jsonb, '{}'::jsonb, 'OK', "
            "'[]'::jsonb, '{}'::jsonb, '[]'::jsonb, false)"
        ),
        {"id": result_id, "r": run_id, "ck": config_key, "rec": record_id},
    )
    return result_id


def insert_call(session: Session, run_id: uuid.UUID, **overrides: object) -> uuid.UUID:
    values: dict = {
        "id": uuid.uuid4(),
        "run_id": run_id,
        "tokens_in": None,
        "tokens_out": None,
        "token_null_reason": "tidak dilaporkan adapter",
        "cost": None,
        "cost_null_reason": "tarif bertanggal belum tersedia",
        "cache_used": False,
    }
    values.update(overrides)
    session.execute(
        text(
            "INSERT INTO model_calls (id, run_id, record_id, config_key, call_kind, attempt, "
            "adapter_kind, adapter_name, model_version, params, status, duration_ms, tokens_in, "
            "tokens_out, token_null_reason, cost, cost_null_reason, cache_used) VALUES "
            "(:id, :run_id, 'DEV-0001', 'P1|k=10|RRF', 'UTAMA', 1, 'SIMULASI', 'simulasi-uji', "
            "'1', '{\"temperature\": 0}'::jsonb, 'BERHASIL', 5, :tokens_in, :tokens_out, "
            ":token_null_reason, :cost, :cost_null_reason, :cache_used)"
        ),
        values,
    )
    return values["id"]


@dataclass
class Chain:
    version_id: uuid.UUID
    entries: dict[str, uuid.UUID]
    check_id: uuid.UUID
    index_id: uuid.UUID
    manifest_id: uuid.UUID
    run_id: uuid.UUID
    result_id: uuid.UUID
    call_id: uuid.UUID


def build_chain(session: Session, user_id: uuid.UUID) -> Chain:
    """Satu baris per tabel fitur 003, saling terhubung, lalu commit."""
    version_id = insert_kbli_version(session)
    entries = insert_chain(session, version_id)
    check_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO kbli_pdf_checks (id, version_id, sample_seed, checker_id, result, "
            "item_counts) VALUES (:id, :v, 7, :u, 'TIDAK_SESUAI', CAST(:counts AS jsonb))"
        ),
        {"id": check_id, "v": version_id, "u": user_id,
         "counts": json.dumps({"KATEGORI": 5, "GOLONGAN_POKOK": 5, "GOLONGAN": 5,
                               "SUBGOLONGAN": 5, "KELOMPOK": 10})},
    )
    session.execute(
        text(
            "INSERT INTO kbli_pdf_check_items (check_id, entry_id, title_ok, description_ok, "
            "scope_notes_ok, note) VALUES (:c, :e, true, false, true, 'catatan uji')"
        ),
        {"c": check_id, "e": entries["01111"]},
    )
    index_id = insert_index(session, version_id)
    insert_embedding(session, index_id, entries["01111"])
    manifest_id = insert_manifest(session, user_id)
    run_id = insert_run(session, user_id, manifest_id)
    result_id = insert_result(session, run_id)
    call_id = insert_call(session, run_id)
    session.commit()
    return Chain(version_id, entries, check_id, index_id, manifest_id, run_id, result_id, call_id)
