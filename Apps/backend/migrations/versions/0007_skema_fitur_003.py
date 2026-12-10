"""Skema fitur 003: kamus KBLI berversi, indeks retrieval, manifest, run benchmark (T021).

Rujukan: specs/003-kamus-kbli-dan-benchmark/data-model.md §1–§9; research R1, R2, R18; KT-126,
KT-127, KT-143, KT-147.

- Ekstensi `vector` dibuat **hanya** bila tersedia di `pg_available_extensions` (R1). Tanpa ekstensi
  migrasi tetap lulus dan mencatat peringatan. Kolom embedding selalu `real[]`; `vector` hanya
  dipakai saat kueri (`CAST(embedding AS vector)`).
- `reference_versions` diperluas dengan kolom sumber/checksum/publikasi/jumlah/pencocokan PDF yang
  wajib untuk `kind='KBLI'`.
- `kbli_entries.book_page`/`.pdf_page` bertipe teks digit (KT-147 pilihan (a)).
- `rule_versions.kind` diperluas dengan tiga aturan dinas; satu versi aktif kosong
  `menunggu-dokumen-dinas` per jenis disisipkan (R18). Isinya tidak dikarang.
- Trigger ketidakberubahan ada di 0008.

Downgrade menghapus tabel fitur 003, versi KBLI, dan tiga versi aturan dinas (trigger 0006 pada
`rule_versions` dinonaktifkan sementara di dalam transaksi migrasi). Ekstensi `vector` tidak
dihapus.

Revision ID: 0007_skema_fitur_003
Revises: 0006_trigger_aturan
Create Date: 2026-12-09
"""

import hashlib
import json
import uuid
import warnings
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_skema_fitur_003"
down_revision: str | None = "0006_trigger_aturan"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
TS = sa.DateTime(timezone=True)
JSONB = postgresql.JSONB()

NAMESPACE = uuid.UUID("5d0b6f1e-0003-4c3a-9a51-7e1d2c000003")  # tetap; jangan diubah

OLD_RULE_KINDS = ("SKALA_USAHA", "NORMALISASI_MODAL")
DINAS_RULE_KINDS = ("ATURAN_PENGODEAN_KBLI", "GLOSARIUM_P2A", "PADANAN_KLASTER")
DINAS_RULE_LABEL = "menunggu-dokumen-dinas"
DINAS_RULE_SOURCE = "Menunggu dokumen dinas (pedoman KBLI DKUKMPP)"
DINAS_RULE_CONTENT: dict = {"entries": []}

SHA_RE = "^[0-9a-f]{64}$"
LEVELS = ("KATEGORI", "GOLONGAN_POKOK", "GOLONGAN", "SUBGOLONGAN", "KELOMPOK")


def canonical_sha256(content: dict) -> str:
    encoded = json.dumps(
        content, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def rule_id(kind: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"rule:{kind}:{DINAS_RULE_LABEL}")


def _in(values: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _kind_check(kinds: Sequence[str]) -> str:
    return f"kind IN ({_in(kinds)})"


def _sha(column: str, nullable: bool = False) -> str:
    check = f"{column} ~ '{SHA_RE}'"
    return f"{column} IS NULL OR {check}" if nullable else check


def _create_vector_extension() -> None:
    bind = op.get_bind()
    available = bind.scalar(
        sa.text("SELECT count(*) FROM pg_available_extensions WHERE name = 'vector'")
    )
    if available:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    else:
        warnings.warn(
            "Ekstensi PostgreSQL 'vector' tidak tersedia; migrasi tetap lulus dan pencarian "
            "vektor memakai cadangan Python (research R1, KT-126).",
            stacklevel=1,
        )


def _extend_reference_versions() -> None:
    table = "reference_versions"
    op.add_column(table, sa.Column("source_filename", sa.Text(), nullable=True))
    op.add_column(table, sa.Column("source_sha256", sa.Text(), nullable=True))
    op.add_column(table, sa.Column("publication", sa.Text(), nullable=True))
    op.add_column(table, sa.Column("entry_counts", JSONB, nullable=True))
    op.add_column(table, sa.Column("loaded_by", UUID, nullable=True))
    op.add_column(table, sa.Column("pdf_match_status", sa.Text(), nullable=True))
    op.add_column(table, sa.Column("pdf_matched_at", TS, nullable=True))
    op.add_column(table, sa.Column("pdf_matched_by", UUID, nullable=True))
    op.create_foreign_key(op.f("fk_reference_versions_loaded_by_users"), table, "users",
                          ["loaded_by"], ["id"])
    op.create_foreign_key(op.f("fk_reference_versions_pdf_matched_by_users"), table, "users",
                          ["pdf_matched_by"], ["id"])
    op.create_check_constraint(op.f("ck_reference_versions_kbli_fields_required"), table,
        "kind <> 'KBLI' OR (source_filename IS NOT NULL AND source_sha256 IS NOT NULL "
        "AND publication IS NOT NULL AND entry_counts IS NOT NULL "
        "AND pdf_match_status IS NOT NULL)",
    )
    op.create_check_constraint(op.f("ck_reference_versions_source_sha256_format"), table,
                               _sha("source_sha256", True))
    op.create_check_constraint(op.f("ck_reference_versions_pdf_match_status_known"), table,
        "pdf_match_status IS NULL OR pdf_match_status IN ('BELUM_DICOCOKKAN', 'DICOCOKKAN')",
    )
    op.create_check_constraint(op.f("ck_reference_versions_pdf_matched_fields"), table,
        "(pdf_match_status = 'DICOCOKKAN') = "
        "(pdf_matched_at IS NOT NULL AND pdf_matched_by IS NOT NULL) "
        "OR pdf_match_status IS NULL",
    )
    op.create_unique_constraint(op.f("uq_reference_versions_kind_source_sha256"), table,
                                ["kind", "source_sha256"])


def _code_format_check() -> str:
    # Hanya memeriksa tingkat yang dikenal; tingkat tak dikenal ditolak `level_known`.
    return (
        "CASE level "
        "WHEN 'KATEGORI' THEN code ~ '^[A-V]$' "
        "WHEN 'GOLONGAN_POKOK' THEN code ~ '^[0-9]{2}$' "
        "WHEN 'GOLONGAN' THEN code ~ '^[0-9]{3}$' "
        "WHEN 'SUBGOLONGAN' THEN code ~ '^[0-9]{4}$' "
        "WHEN 'KELOMPOK' THEN code ~ '^[0-9]{5}$' "
        "ELSE true END"
    )


def _create_kbli_tables() -> None:
    op.create_table(
        "kbli_entries",
        sa.Column("id", UUID, nullable=False),
        sa.Column("version_id", UUID, nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("parent_code", sa.Text(), nullable=True),
        sa.Column("category_code", sa.Text(), nullable=False),
        sa.Column("book_page", sa.Text(), nullable=False),
        sa.Column("pdf_page", sa.Text(), nullable=False),
        sa.Column("source_sheet", sa.Text(), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kbli_entries")),
        sa.ForeignKeyConstraint(["version_id"], ["reference_versions.id"],
                                name=op.f("fk_kbli_entries_version_id_reference_versions")),
        sa.UniqueConstraint("version_id", "code", name=op.f("uq_kbli_entries_version_id_code")),
        sa.ForeignKeyConstraint(
            ["version_id", "parent_code"], ["kbli_entries.version_id", "kbli_entries.code"],
            name=op.f("fk_kbli_entries_parent"), deferrable=True, initially="DEFERRED",
        ),
        sa.CheckConstraint(f"level IN ({_in(LEVELS)})", name=op.f("ck_kbli_entries_level_known")),
        sa.CheckConstraint(_code_format_check(), name=op.f("ck_kbli_entries_code_format")),
        sa.CheckConstraint("(level = 'KATEGORI') = (parent_code IS NULL)",
                           name=op.f("ck_kbli_entries_parent_required")),
        sa.CheckConstraint("category_code ~ '^[A-V]$'",
                           name=op.f("ck_kbli_entries_category_format")),
        sa.CheckConstraint("title <> '' AND title = btrim(title)",
                           name=op.f("ck_kbli_entries_title_trimmed")),
        sa.CheckConstraint("book_page ~ '^[0-9]+$' AND pdf_page ~ '^[0-9]+$'",
                           name=op.f("ck_kbli_entries_page_digits")),
        sa.CheckConstraint("source_row > 0", name=op.f("ck_kbli_entries_source_row_positive")),
    )
    op.create_index("ix_kbli_entries_version_level_code", "kbli_entries",
                    ["version_id", "level", "code"])

    op.create_table(
        "kbli_pdf_checks",
        sa.Column("id", UUID, nullable=False),
        sa.Column("version_id", UUID, nullable=False),
        sa.Column("sample_seed", sa.Integer(), nullable=False),
        sa.Column("checker_id", UUID, nullable=False),
        sa.Column("checked_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("item_counts", JSONB, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kbli_pdf_checks")),
        sa.ForeignKeyConstraint(["version_id"], ["reference_versions.id"],
                                name=op.f("fk_kbli_pdf_checks_version_id_reference_versions")),
        sa.ForeignKeyConstraint(["checker_id"], ["users.id"],
                                name=op.f("fk_kbli_pdf_checks_checker_id_users")),
        sa.CheckConstraint("result IN ('SESUAI', 'TIDAK_SESUAI')",
                           name=op.f("ck_kbli_pdf_checks_result_known")),
        sa.CheckConstraint(
            "COALESCE((item_counts->>'KATEGORI')::int, 0) >= 5 "
            "AND COALESCE((item_counts->>'GOLONGAN_POKOK')::int, 0) >= 5 "
            "AND COALESCE((item_counts->>'GOLONGAN')::int, 0) >= 5 "
            "AND COALESCE((item_counts->>'SUBGOLONGAN')::int, 0) >= 5 "
            "AND COALESCE((item_counts->>'KELOMPOK')::int, 0) >= 10 "
            "AND COALESCE((item_counts->>'KATEGORI')::int, 0) "
            "+ COALESCE((item_counts->>'GOLONGAN_POKOK')::int, 0) "
            "+ COALESCE((item_counts->>'GOLONGAN')::int, 0) "
            "+ COALESCE((item_counts->>'SUBGOLONGAN')::int, 0) "
            "+ COALESCE((item_counts->>'KELOMPOK')::int, 0) >= 30",
            name=op.f("ck_kbli_pdf_checks_item_counts_minimum"),
        ),
    )
    op.create_table(
        "kbli_pdf_check_items",
        sa.Column("check_id", UUID, nullable=False),
        sa.Column("entry_id", UUID, nullable=False),
        sa.Column("title_ok", sa.Boolean(), nullable=False),
        sa.Column("description_ok", sa.Boolean(), nullable=False),
        sa.Column("scope_notes_ok", sa.Boolean(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("check_id", "entry_id", name=op.f("pk_kbli_pdf_check_items")),
        sa.ForeignKeyConstraint(["check_id"], ["kbli_pdf_checks.id"],
                                name=op.f("fk_kbli_pdf_check_items_check_id_kbli_pdf_checks")),
        sa.ForeignKeyConstraint(["entry_id"], ["kbli_entries.id"],
                                name=op.f("fk_kbli_pdf_check_items_entry_id_kbli_entries")),
    )


def _create_retrieval_tables() -> None:
    op.create_table(
        "retrieval_indexes",
        sa.Column("id", UUID, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("kbli_version_id", UUID, nullable=False),
        sa.Column("normalizer_version", sa.Text(), nullable=False),
        sa.Column("params", JSONB, nullable=False),
        sa.Column("indexed_text_sha256", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("embedding_model_name", sa.Text(), nullable=True),
        sa.Column("embedding_model_version", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_indexes")),
        sa.ForeignKeyConstraint(["kbli_version_id"], ["reference_versions.id"],
                                name=op.f("fk_retrieval_indexes_kbli_version_id_reference_versions")),
        sa.UniqueConstraint("kind", "kbli_version_id", "normalizer_version", "content_sha256",
                            name=op.f("uq_retrieval_indexes_content")),
        sa.CheckConstraint("kind IN ('BM25', 'EMBEDDING')",
                           name=op.f("ck_retrieval_indexes_kind_known")),
        sa.CheckConstraint(
            "kind <> 'EMBEDDING' OR (embedding_model_name IS NOT NULL "
            "AND embedding_model_version IS NOT NULL)",
            name=op.f("ck_retrieval_indexes_embedding_model_required"),
        ),
        sa.CheckConstraint(f"{_sha('indexed_text_sha256')} AND {_sha('content_sha256')}",
                           name=op.f("ck_retrieval_indexes_sha256_format")),
    )
    op.create_table(
        "kbli_embeddings",
        sa.Column("index_id", UUID, nullable=False),
        sa.Column("entry_id", UUID, nullable=False),
        sa.Column("embedding", postgresql.ARRAY(sa.REAL()), nullable=False),
        sa.PrimaryKeyConstraint("index_id", "entry_id", name=op.f("pk_kbli_embeddings")),
        sa.ForeignKeyConstraint(["index_id"], ["retrieval_indexes.id"],
                                name=op.f("fk_kbli_embeddings_index_id_retrieval_indexes")),
        sa.ForeignKeyConstraint(["entry_id"], ["kbli_entries.id"],
                                name=op.f("fk_kbli_embeddings_entry_id_kbli_entries")),
        # Tetap 256-d selama hanya `simulasi-hash-v1` (data-model §4); larik kosong/berdimensi
        # ganda/berisi NULL ditolak.
        sa.CheckConstraint(
            "array_ndims(embedding) = 1 AND COALESCE(array_length(embedding, 1), 0) = 256 "
            "AND array_position(embedding, NULL) IS NULL",
            name=op.f("ck_kbli_embeddings_embedding_dim"),
        ),
    )


def _create_benchmark_tables() -> None:
    op.create_table(
        "dev_manifests",
        sa.Column("id", UUID, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("directory_key", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("dataset_label", sa.Text(), nullable=False),
        sa.Column("labels_available", sa.Boolean(), nullable=True),
        sa.Column("warnings", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("registered_by", UUID, nullable=False),
        sa.Column("registered_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_manifests")),
        sa.ForeignKeyConstraint(["registered_by"], ["users.id"],
                                name=op.f("fk_dev_manifests_registered_by_users")),
        sa.CheckConstraint("kind IN ('PENGEMBANGAN', 'DAFTAR_ID_UJI')",
                           name=op.f("ck_dev_manifests_kind_known")),
        # Nama berkas saja, tanpa folder; minimal satu karakter sebelum `.json`.
        sa.CheckConstraint(r"filename ~ '^[A-Za-z0-9._-]+\.json$' AND filename <> '.json'",
                           name=op.f("ck_dev_manifests_filename_format")),
        sa.CheckConstraint("directory_key IN ('synthetic', 'benchmark-local')",
                           name=op.f("ck_dev_manifests_directory_key_known")),
        sa.CheckConstraint(_sha("sha256"), name=op.f("ck_dev_manifests_sha256_format")),
        sa.CheckConstraint("record_count >= 0",
                           name=op.f("ck_dev_manifests_record_count_nonnegative")),
        sa.CheckConstraint(
            "(kind = 'PENGEMBANGAN' AND dataset_label IN ('SINTETIS', 'GOLD_STANDARD')) "
            "OR (kind = 'DAFTAR_ID_UJI' AND dataset_label IN ('SINTETIS', 'RESMI'))",
            name=op.f("ck_dev_manifests_dataset_label_known"),
        ),
        sa.CheckConstraint("(kind = 'PENGEMBANGAN') = (labels_available IS NOT NULL)",
                           name=op.f("ck_dev_manifests_labels_available_kind")),
        sa.CheckConstraint("jsonb_typeof(warnings) = 'array'",
                           name=op.f("ck_dev_manifests_warnings_array")),
    )
    op.create_index("uq_dev_manifests_active_test_list", "dev_manifests", [sa.text("(true)")],
                    unique=True,
                    postgresql_where=sa.text("kind = 'DAFTAR_ID_UJI' AND is_active"))

    op.create_table(
        "benchmark_runs",
        sa.Column("id", UUID, nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("config_sha256", sa.Text(), nullable=False),
        sa.Column("manifest_id", UUID, nullable=False),
        sa.Column("manifest_sha256", sa.Text(), nullable=False),
        sa.Column("test_id_list_id", UUID, nullable=True),
        sa.Column("run_manifest", JSONB, nullable=False),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("simulation_label", sa.Text(), nullable=True),
        sa.Column("rejection_reasons", JSONB, server_default=sa.text("'[]'::jsonb"),
                  nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("progress_done", sa.Integer(), server_default="0", nullable=False),
        sa.Column("progress_total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("summary", JSONB, nullable=True),
        sa.Column("created_by", UUID, nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", TS, nullable=True),
        sa.Column("finished_at", TS, nullable=True),
        sa.Column("idempotency_key", UUID, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_runs")),
        sa.ForeignKeyConstraint(["manifest_id"], ["dev_manifests.id"],
                                name=op.f("fk_benchmark_runs_manifest_id_dev_manifests")),
        sa.ForeignKeyConstraint(["test_id_list_id"], ["dev_manifests.id"],
                                name=op.f("fk_benchmark_runs_test_id_list_id_dev_manifests")),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"],
                                name=op.f("fk_benchmark_runs_created_by_users")),
        sa.UniqueConstraint("created_by", "idempotency_key",
                            name=op.f("uq_benchmark_runs_created_by_idempotency_key")),
        sa.CheckConstraint(
            "status IN ('ANTRE', 'BERJALAN', 'SELESAI', 'GAGAL', 'DITOLAK')",
            name=op.f("ck_benchmark_runs_status_known"),
        ),
        sa.CheckConstraint("mode IN ('demo', 'development', 'research')",
                           name=op.f("ck_benchmark_runs_mode_known")),
        sa.CheckConstraint(f"{_sha('config_sha256')} AND {_sha('manifest_sha256')}",
                           name=op.f("ck_benchmark_runs_sha256_format")),
        sa.CheckConstraint("NOT is_simulated OR simulation_label IS NOT NULL",
                           name=op.f("ck_benchmark_runs_simulation_label")),
        sa.CheckConstraint(
            "jsonb_typeof(rejection_reasons) = 'array' AND "
            "(status <> 'DITOLAK' OR jsonb_array_length(rejection_reasons) > 0)",
            name=op.f("ck_benchmark_runs_rejection_reasons"),
        ),
        sa.CheckConstraint(
            "progress_done >= 0 AND progress_total >= 0 AND progress_done <= progress_total",
            name=op.f("ck_benchmark_runs_progress_range"),
        ),
    )
    # Paling banyak satu run berjalan (antrean satu thread, R15).
    op.create_index("uq_benchmark_runs_single_running", "benchmark_runs", [sa.text("(true)")],
                    unique=True, postgresql_where=sa.text("status = 'BERJALAN'"))
    op.create_index("ix_benchmark_runs_status_created_at", "benchmark_runs",
                    ["status", "created_at"])

    op.create_table(
        "benchmark_record_results",
        sa.Column("id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("config_key", sa.Text(), nullable=False),
        sa.Column("record_id", sa.Text(), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("masking_counts", JSONB, nullable=False),
        sa.Column("retrieval_status", sa.Text(), nullable=False),
        sa.Column("candidates", JSONB, nullable=False),
        sa.Column("raw_output", sa.Text(), nullable=True),
        sa.Column("raw_output_masking_counts", JSONB, nullable=False),
        sa.Column("violations", JSONB, nullable=False),
        sa.Column("predicted_class", sa.Text(), nullable=True),
        sa.Column("predicted_major_group", sa.Text(), nullable=True),
        sa.Column("output_status", sa.Text(), nullable=True),
        sa.Column("is_abstain", sa.Boolean(), nullable=False),
        sa.Column("label_major_group", sa.Text(), nullable=True),
        sa.Column("label_class", sa.Text(), nullable=True),
        sa.Column("exclusion_reason", sa.Text(), nullable=True),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_record_results")),
        sa.ForeignKeyConstraint(["run_id"], ["benchmark_runs.id"],
                                name=op.f("fk_benchmark_record_results_run_id_benchmark_runs")),
        sa.UniqueConstraint("run_id", "config_key", "record_id",
                            name=op.f("uq_benchmark_record_results_run_id_config_key_record_id")),
        sa.CheckConstraint(
            "retrieval_status IN ('OK', 'KANDIDAT_KOSONG', 'TIDAK_DIJALANKAN')",
            name=op.f("ck_benchmark_record_results_retrieval_status_known"),
        ),
        sa.CheckConstraint(
            "output_status IS NULL OR output_status IN ('TERKODE', 'PERLU_VERIFIKASI')",
            name=op.f("ck_benchmark_record_results_output_status_known"),
        ),
        sa.CheckConstraint(
            "exclusion_reason IS NULL OR exclusion_reason IN "
            "('INFORMASI_TIDAK_MEMADAI', 'CONTOH_P2B', 'TANPA_LABEL')",
            name=op.f("ck_benchmark_record_results_exclusion_reason_known"),
        ),
        sa.CheckConstraint(
            "(predicted_class IS NULL OR predicted_class ~ '^[0-9]{5}$') "
            "AND (predicted_major_group IS NULL OR predicted_major_group ~ '^[0-9]{2}$') "
            "AND (label_class IS NULL OR label_class ~ '^[0-9]{5}$') "
            "AND (label_major_group IS NULL OR label_major_group ~ '^[0-9]{2}$')",
            name=op.f("ck_benchmark_record_results_code_format"),
        ),
    )

    op.create_table(
        "model_calls",
        sa.Column("id", UUID, nullable=False),
        sa.Column("run_id", UUID, nullable=False),
        sa.Column("record_id", sa.Text(), nullable=True),
        sa.Column("config_key", sa.Text(), nullable=True),
        sa.Column("call_kind", sa.Text(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("sample_index", sa.Integer(), nullable=True),
        sa.Column("adapter_kind", sa.Text(), nullable=False),
        sa.Column("adapter_name", sa.Text(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("params", JSONB, nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("token_null_reason", sa.Text(), nullable=True),
        sa.Column("cost", sa.Numeric(), nullable=True),
        sa.Column("cost_currency", sa.Text(), nullable=True),
        sa.Column("tariff_ref", sa.Text(), nullable=True),
        sa.Column("cost_null_reason", sa.Text(), nullable=True),
        sa.Column("cache_used", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_calls")),
        sa.ForeignKeyConstraint(["run_id"], ["benchmark_runs.id"],
                                name=op.f("fk_model_calls_run_id_benchmark_runs")),
        sa.CheckConstraint(
            "call_kind IN ('UTAMA', 'ULANGAN', 'SAMPEL_KONSISTENSI', 'RETRY', "
            "'EMBEDDING_KUERI')",
            name=op.f("ck_model_calls_call_kind_known"),
        ),
        # `MODEL_MAX_RETRIES` dibatasi 0–5, jadi percobaan paling banyak 6.
        sa.CheckConstraint("attempt BETWEEN 1 AND 6", name=op.f("ck_model_calls_attempt_range")),
        sa.CheckConstraint("sample_index IS NULL OR sample_index >= 0",
                           name=op.f("ck_model_calls_sample_index_nonnegative")),
        sa.CheckConstraint(
            "status IN ('BERHASIL', 'GAGAL', 'TIMEOUT', 'DITOLAK_PEMERIKSAAN')",
            name=op.f("ck_model_calls_status_known"),
        ),
        sa.CheckConstraint("duration_ms >= 0", name=op.f("ck_model_calls_duration_nonnegative")),
        sa.CheckConstraint(
            "(tokens_in IS NULL OR tokens_in >= 0) AND (tokens_out IS NULL OR tokens_out >= 0)",
            name=op.f("ck_model_calls_tokens_nonnegative"),
        ),
        sa.CheckConstraint(
            "(tokens_in IS NOT NULL AND tokens_out IS NOT NULL) OR token_null_reason IS NOT NULL",
            name=op.f("ck_model_calls_token_null_reason"),
        ),
        sa.CheckConstraint("cost IS NOT NULL OR cost_null_reason IS NOT NULL",
                           name=op.f("ck_model_calls_cost_null_reason")),
        sa.CheckConstraint("cost IS NULL OR (cost >= 0 AND cost_currency IS NOT NULL)",
                           name=op.f("ck_model_calls_cost_currency")),
        sa.CheckConstraint("cache_used = false", name=op.f("ck_model_calls_cache_not_used")),
    )
    op.create_index("ix_model_calls_run_id", "model_calls", ["run_id"])


def _extend_rule_kinds() -> None:
    op.drop_constraint(op.f("ck_rule_versions_kind_known"), "rule_versions", type_="check")
    op.create_check_constraint(op.f("ck_rule_versions_kind_known"), "rule_versions",
                               _kind_check(OLD_RULE_KINDS + DINAS_RULE_KINDS))
    rules = sa.table(
        "rule_versions",
        sa.column("id", UUID),
        sa.column("kind", sa.Text()),
        sa.column("version_label", sa.Text()),
        sa.column("source_reference", sa.Text()),
        sa.column("content", JSONB),
        sa.column("content_sha256", sa.Text()),
        sa.column("is_example", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(
        rules,
        [
            {
                "id": rule_id(kind),
                "kind": kind,
                "version_label": DINAS_RULE_LABEL,
                "source_reference": DINAS_RULE_SOURCE,
                "content": DINAS_RULE_CONTENT,
                "content_sha256": canonical_sha256(DINAS_RULE_CONTENT),
                "is_example": False,
                "is_active": True,
            }
            for kind in DINAS_RULE_KINDS
        ],
    )


def upgrade() -> None:
    _create_vector_extension()
    _extend_reference_versions()
    _create_kbli_tables()
    _create_retrieval_tables()
    _create_benchmark_tables()
    _extend_rule_kinds()


def downgrade() -> None:
    # Trigger 0006 menolak DELETE pada rule_versions; dimatikan hanya di dalam transaksi ini.
    op.execute("ALTER TABLE rule_versions DISABLE TRIGGER rule_versions_guard")
    op.execute(f"DELETE FROM rule_versions WHERE kind IN ({_in(DINAS_RULE_KINDS)})")
    op.execute("ALTER TABLE rule_versions ENABLE TRIGGER rule_versions_guard")
    op.drop_constraint(op.f("ck_rule_versions_kind_known"), "rule_versions", type_="check")
    op.create_check_constraint(op.f("ck_rule_versions_kind_known"), "rule_versions",
                               _kind_check(OLD_RULE_KINDS))

    for table in ("model_calls", "benchmark_record_results", "benchmark_runs", "dev_manifests",
                  "kbli_embeddings", "retrieval_indexes", "kbli_pdf_check_items",
                  "kbli_pdf_checks", "kbli_entries"):
        op.drop_table(table)

    op.execute("DELETE FROM reference_versions WHERE kind = 'KBLI'")
    table = "reference_versions"
    op.drop_constraint(op.f("uq_reference_versions_kind_source_sha256"), table, type_="unique")
    for name in ("kbli_fields_required", "source_sha256_format", "pdf_match_status_known",
                 "pdf_matched_fields"):
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.drop_constraint(op.f("fk_reference_versions_loaded_by_users"), table, type_="foreignkey")
    op.drop_constraint(op.f("fk_reference_versions_pdf_matched_by_users"), table,
                       type_="foreignkey")
    for column in ("pdf_matched_by", "pdf_matched_at", "pdf_match_status", "loaded_by",
                   "entry_counts", "publication", "source_sha256", "source_filename"):
        op.drop_column(table, column)
    # Ekstensi `vector` sengaja tidak dihapus (R1).
