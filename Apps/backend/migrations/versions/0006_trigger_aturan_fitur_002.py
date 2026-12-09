"""Trigger ketidakberubahan fitur 002 dan data awal aturan berversi (T011; data-model §1–§4, §8).

- `rule_versions`: hanya `is_active` yang boleh berubah; baris tidak dapat dihapus.
- `import_batches`: batch `DIKONFIRMASI`/`DIBATALKAN` tidak dapat diubah atau dihapus.
- `import_source_files`: `UPDATE` selalu ditolak; `DELETE` ditolak bila batch `DIKONFIRMASI`.
- `import_rows`: `source_cells` (dan kunci baris) tidak boleh berubah; baris batch final tidak dapat
  diubah atau dihapus.
- `duplicate_staff_markings`: append-only dengan `reject_append_only_change()` dari 0002.
- Data awal: `SKALA_USAHA` `pp7-2021-v1` (isi persis data-model §1) dan `NORMALISASI_MODAL`
  `modal-v1` (uraian aturan R12). `content_sha256` = SHA-256 JSON kanonik (kunci terurut, tanpa
  spasi, UTF-8), fungsi yang sama dengan `app.services.quality.rules.canonical_sha256`.

TRUNCATE (dipakai uji dan `seed --reset`) tidak memicu trigger baris.

Revision ID: 0006_trigger_aturan
Revises: 0005_skema_fitur_002
Create Date: 2026-12-05
"""

import hashlib
import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_trigger_aturan"
down_revision: str | None = "0005_skema_fitur_002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAMESPACE = uuid.UUID("5d0b6f1e-0002-4c3a-9a51-7e1d2c000002")  # tetap; jangan diubah

SCALE_RULE_LABEL = "pp7-2021-v1"
SCALE_RULE_SOURCE = "PP 7/2021 Pasal 35 ayat (3) dan (5)"
SCALE_RULE_CONTENT: dict = {
    "capital_upper_bounds": {"MIKRO": 1000000000, "KECIL": 5000000000, "MENENGAH": 10000000000},
    "sales_upper_bounds": {"MIKRO": 2000000000, "KECIL": 15000000000, "MENENGAH": 50000000000},
    "bounds_inclusive": True,
    "capital_excludes_land_building_note": True,
    "sales_band_ranges": {
        "status": "contoh, menunggu konfirmasi dinas",
        "bands": {
            "S1": [0, 25000000],
            "S2": [25000000, 100000000],
            "S3": [100000000, 500000000],
            "S4": [500000000, None],
        },
        "upper_exclusive": True,
    },
    "single_policy": {"status": "BELUM_AKTIF", "decision_reference": None},
}

CAPITAL_RULE_LABEL = "modal-v1"
CAPITAL_RULE_SOURCE = "Spec fitur 002 FR-020–FR-022; research R12 (aturan tambahan prototipe)"
CAPITAL_RULE_CONTENT: dict = {
    "description": (
        "Uraian urutan aturan normalisasi modal untuk penelusuran. Logika berada di "
        "app/services/quality/capital.py dengan CAPITAL_RULE_VERSION yang sama."
    ),
    "steps": [
        "1. Sel kosong, atau teks '-', '–', '—' setelah dipangkas: KOSONG (tetap kosong, bukan 0).",
        "2. Sel angka bulat >= 0: nilai itu (OK, tanpa temuan). Sel angka berpecahan: AMBIGU. "
        "Sel angka negatif: NEGATIF. Sel rumus tanpa nilai tersimpan: RUMUS_TANPA_NILAI.",
        "3. Teks: huruf kecil; hapus awalan rp, rp., idr; hapus akhiran ',-' atau '.-'; "
        "hapus spasi.",
        "4. Penanda perkiraan atau rentang (sekitar, kurang lebih, ±, +-, ~, s/d, sampai, atau, "
        "'-' di antara dua angka): AMBIGU. Diawali '-' lalu angka: NEGATIF.",
        "5. Hanya angka: bilangan bulat (NORMALISASI).",
        "6. Angka berkelompok dengan pemisah ribuan seragam (titik atau koma) dan desimal ,00/.00 "
        "berpemisah lain: bilangan bulat. Satu kelompok tanpa awalan rp, desimal bukan 00, atau "
        "angka desimal tanpa satuan: AMBIGU.",
        "7. Angka + satuan rb, ribu, jt, juta, miliar, milyar: dikalikan 10^3/10^6/10^9; hasil "
        "harus bulat. Satuan lain (m, k, satuan ganda) atau pecahan tiga digit: AMBIGU.",
        "8. Selain itu: BUKAN_ANGKA.",
    ],
    "statuses": {
        "OK": "sel angka bulat",
        "NORMALISASI": "teks dinormalisasi; temuan MODAL_DINORMALISASI",
        "KOSONG": "kosong di sumber",
        "AMBIGU": "bermasalah",
        "NEGATIF": "bermasalah",
        "BUKAN_ANGKA": "bermasalah",
        "RUMUS_TANPA_NILAI": "bermasalah",
    },
}


def canonical_sha256(content: dict) -> str:
    encoded = json.dumps(
        content, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


RULES = (
    ("SKALA_USAHA", SCALE_RULE_LABEL, SCALE_RULE_SOURCE, SCALE_RULE_CONTENT, True),
    ("NORMALISASI_MODAL", CAPITAL_RULE_LABEL, CAPITAL_RULE_SOURCE, CAPITAL_RULE_CONTENT, False),
)


def rule_id(kind: str, label: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"rule:{kind}:{label}")


FUNCTIONS = {
    "reject_rule_version_change": """
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Tabel rule_versions: baris aturan tidak dapat dihapus.';
            END IF;
            IF (NEW.id, NEW.kind, NEW.version_label, NEW.source_reference, NEW.content,
                NEW.content_sha256, NEW.is_example, NEW.created_at)
               IS DISTINCT FROM
               (OLD.id, OLD.kind, OLD.version_label, OLD.source_reference, OLD.content,
                OLD.content_sha256, OLD.is_example, OLD.created_at) THEN
                RAISE EXCEPTION 'Tabel rule_versions: hanya is_active yang boleh diubah.';
            END IF;
            RETURN NEW;
        END;
    """,
    "reject_final_batch_change": """
        BEGIN
            IF OLD.status IN ('DIKONFIRMASI', 'DIBATALKAN') THEN
                RAISE EXCEPTION 'Tabel import_batches: batch berstatus % tidak dapat diubah '
                    'atau dihapus.', OLD.status;
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
    """,
    "reject_source_file_change": """
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'Tabel import_source_files: berkas sumber tidak dapat diubah.';
            END IF;
            IF EXISTS (SELECT 1 FROM import_batches
                       WHERE id = OLD.batch_id AND status = 'DIKONFIRMASI') THEN
                RAISE EXCEPTION 'Tabel import_source_files: berkas batch terkonfirmasi tidak '
                    'dapat dihapus.';
            END IF;
            RETURN OLD;
        END;
    """,
    "reject_import_row_change": """
        BEGIN
            IF EXISTS (SELECT 1 FROM import_batches
                       WHERE id = OLD.batch_id AND status IN ('DIKONFIRMASI', 'DIBATALKAN')) THEN
                RAISE EXCEPTION 'Tabel import_rows: baris batch final tidak dapat diubah atau '
                    'dihapus (%).', TG_OP;
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            IF NEW.source_cells IS DISTINCT FROM OLD.source_cells
               OR NEW.batch_id IS DISTINCT FROM OLD.batch_id
               OR NEW.row_number IS DISTINCT FROM OLD.row_number THEN
                RAISE EXCEPTION 'Tabel import_rows: source_cells, batch_id, dan row_number '
                    'tidak dapat diubah.';
            END IF;
            RETURN NEW;
        END;
    """,
}

TRIGGERS = (
    ("rule_versions_guard", "rule_versions", "reject_rule_version_change"),
    ("import_batches_guard", "import_batches", "reject_final_batch_change"),
    ("import_source_files_guard", "import_source_files", "reject_source_file_change"),
    ("import_rows_guard", "import_rows", "reject_import_row_change"),
    ("duplicate_staff_markings_append_only", "duplicate_staff_markings",
     "reject_append_only_change"),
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

    rules = sa.table(
        "rule_versions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("kind", sa.Text()),
        sa.column("version_label", sa.Text()),
        sa.column("source_reference", sa.Text()),
        sa.column("content", postgresql.JSONB()),
        sa.column("content_sha256", sa.Text()),
        sa.column("is_example", sa.Boolean()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(
        rules,
        [
            {
                "id": rule_id(kind, label),
                "kind": kind,
                "version_label": label,
                "source_reference": source,
                "content": content,
                "content_sha256": canonical_sha256(content),
                "is_example": is_example,
                "is_active": True,
            }
            for kind, label, source, content, is_example in RULES
        ],
    )


def downgrade() -> None:
    for trigger, table, _function in TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {trigger} ON {table}")
    for name in FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {name}()")
    ids = ", ".join(f"'{rule_id(kind, label)}'" for kind, label, *_ in RULES)
    op.execute(f"DELETE FROM rule_versions WHERE id IN ({ids})")
