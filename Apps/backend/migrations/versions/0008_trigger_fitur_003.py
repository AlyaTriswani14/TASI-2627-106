"""Trigger ketidakberubahan fitur 003 (T022; research R17, KT-142; data-model §1, §6, §7).

- Append-only (`reject_append_only_change()` dari 0002): `kbli_entries`, `kbli_embeddings`,
  `kbli_pdf_checks`, `kbli_pdf_check_items`, `model_calls`, `benchmark_record_results`.
- `dev_manifests`: hanya `is_active` yang boleh berubah; baris tidak dapat dihapus.
- `benchmark_runs`: konfigurasi, checksum, manifest, mode, dan pembuat beku sejak insert; hanya
  status, kemajuan, ringkasan, alasan penolakan, galat, `started_at`, dan `finished_at` yang boleh
  berubah, dan hanya selama status belum final (`SELESAI`, `GAGAL`, `DITOLAK`). Baris tidak dapat
  dihapus.
- `reference_versions`: hanya `is_active` dan tiga kolom pencocokan PDF yang boleh berubah; kolom
  PDF hanya boleh berpindah `BELUM_DICOCOKKAN → DICOCOKKAN`. Versi `KBLI` tidak dapat dihapus
  (versi `WILAYAH` mengikuti perilaku fitur 001).

TRUNCATE (dipakai uji dan `seed --reset`) tidak memicu trigger baris.

Revision ID: 0008_trigger_fitur_003
Revises: 0007_skema_fitur_003
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_trigger_fitur_003"
down_revision: str | None = "0007_skema_fitur_003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPEND_ONLY_TABLES = (
    "kbli_entries",
    "kbli_embeddings",
    "kbli_pdf_checks",
    "kbli_pdf_check_items",
    "model_calls",
    "benchmark_record_results",
)

FUNCTIONS = {
    "reject_dev_manifest_change": """
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Tabel dev_manifests: manifest terdaftar tidak dapat dihapus.';
            END IF;
            IF (to_jsonb(NEW) - 'is_active') IS DISTINCT FROM (to_jsonb(OLD) - 'is_active') THEN
                RAISE EXCEPTION 'Tabel dev_manifests: hanya is_active yang boleh diubah.';
            END IF;
            RETURN NEW;
        END;
    """,
    "reject_benchmark_run_change": """
        DECLARE
            mutable text[] := ARRAY['status', 'progress_done', 'progress_total', 'summary',
                                    'rejection_reasons', 'error_summary', 'started_at',
                                    'finished_at'];
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Tabel benchmark_runs: run tidak dapat dihapus.';
            END IF;
            IF OLD.status IN ('SELESAI', 'GAGAL', 'DITOLAK') THEN
                RAISE EXCEPTION 'Tabel benchmark_runs: run berstatus % sudah final dan tidak '
                    'dapat diubah.', OLD.status;
            END IF;
            IF (to_jsonb(NEW) - mutable) IS DISTINCT FROM (to_jsonb(OLD) - mutable) THEN
                RAISE EXCEPTION 'Tabel benchmark_runs: konfigurasi, checksum, manifest, mode, '
                    'dan pembuat run beku sejak dibuat.';
            END IF;
            RETURN NEW;
        END;
    """,
    "reject_reference_version_change": """
        DECLARE
            mutable text[] := ARRAY['is_active', 'pdf_match_status', 'pdf_matched_at',
                                    'pdf_matched_by'];
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.kind = 'KBLI' THEN
                    RAISE EXCEPTION 'Tabel reference_versions: versi KBLI tidak dapat dihapus.';
                END IF;
                RETURN OLD;
            END IF;
            IF (to_jsonb(NEW) - mutable) IS DISTINCT FROM (to_jsonb(OLD) - mutable) THEN
                RAISE EXCEPTION 'Tabel reference_versions: hanya is_active dan kolom '
                    'pencocokan PDF yang boleh diubah.';
            END IF;
            IF (NEW.pdf_match_status, NEW.pdf_matched_at, NEW.pdf_matched_by)
               IS DISTINCT FROM (OLD.pdf_match_status, OLD.pdf_matched_at, OLD.pdf_matched_by)
               AND NOT (OLD.pdf_match_status = 'BELUM_DICOCOKKAN'
                        AND NEW.pdf_match_status = 'DICOCOKKAN') THEN
                RAISE EXCEPTION 'Tabel reference_versions: status pencocokan PDF hanya boleh '
                    'berubah dari BELUM_DICOCOKKAN menjadi DICOCOKKAN.';
            END IF;
            RETURN NEW;
        END;
    """,
}

TRIGGERS = (
    ("dev_manifests_guard", "dev_manifests", "reject_dev_manifest_change"),
    ("benchmark_runs_guard", "benchmark_runs", "reject_benchmark_run_change"),
    ("reference_versions_guard", "reference_versions", "reject_reference_version_change"),
) + tuple(
    (f"{table}_append_only", table, "reject_append_only_change") for table in APPEND_ONLY_TABLES
)


def upgrade() -> None:
    for name, body in FUNCTIONS.items():
        op.execute(
            f"CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $${body}$$;"
        )
    for trigger, table, function in TRIGGERS:
        op.execute(
            f"CREATE TRIGGER {trigger} BEFORE UPDATE OR DELETE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION {function}();"
        )


def downgrade() -> None:
    for trigger, table, _function in TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {trigger} ON {table}")
    for name in FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {name}()")
