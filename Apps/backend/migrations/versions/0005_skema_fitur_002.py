"""Skema fitur 002: aturan berversi, batch impor, snapshot, penandaan duplikat (T010).

Rujukan: specs/002-impor-dan-kualitas-data/data-model.md §1–§9; research R10, R11, R15, R17.

- Tabel baru: `rule_versions`, `import_batches`, `import_source_files`, `import_rows`,
  `duplicate_staff_markings`. Status `DIMUSNAHKAN` dan kolom pemusnahan (§12, FR-033) tidak dibuat.
- Kolom baru pada `businesses`, `business_identity`, `duplicate_reviews`, `audit_events`.
- `audit_events.revision_after` menjadi nullable karena kejadian batch/pasangan tidak punya revisi
  usaha; cek sasaran tetap mewajibkannya untuk tindakan usaha (KT-85).
- Cek alasan audit dan cek sasaran ditulis sebagai teks tetap di bawah, disalin dari
  `app/models/audit.py`; uji `test_schema_fitur_002.py` memastikan keduanya sama (KT-36).
- Kunci identitas data lama diisi dengan salinan `identity_key` (R10) agar migrasi tidak bergantung
  pada kode aplikasi yang dapat berubah.

Downgrade mengembalikan skema 0004 bila belum ada data impor/penandaan; kejadian audit batch atau
pasangan duplikat bersumber impor (append-only) membuat downgrade gagal, dan itu disengaja.

Revision ID: 0005_skema_fitur_002
Revises: 0004_enum_fitur_002
Create Date: 2026-12-05
"""

import re
import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_skema_fitur_002"
down_revision: str | None = "0004_enum_fitur_002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
TS = sa.DateTime(timezone=True)
JSONB = postgresql.JSONB()

# Disalin dari app.models.audit._reason_check_sql() / _target_check_sql() (KT-36).
AUDIT_REASON_CHECK = (
    "(action = 'BUSINESS_CREATED' AND (reason IS NOT NULL AND reason IN ('PENDATAAN_BARU', "
    "'DATA_AWAL_SINTETIS', 'IMPOR_DATA'))) OR (action = 'BUSINESS_UPDATED' AND (reason IS "
    "NULL OR (reason IS NOT NULL AND reason IN ('KOREKSI_ISIAN', 'PEMUTAKHIRAN_USAHA')))) OR "
    "(action = 'STATUS_CHANGED' AND (reason IS NOT NULL AND reason IN ('KOREKSI_STATUS', "
    "'PERUBAHAN_KEADAAN_USAHA'))) OR (action = 'DUPLICATE_CONTINUED' AND (reason IS NOT NULL "
    "AND reason IN ('DUPLIKAT_DITINJAU', 'USAHA_BERBEDA_MENURUT_SUMBER', "
    "'PERLU_PENINJAUAN_STAF'))) OR (action = 'IMPORT_UPLOADED' AND reason IS NULL) OR (action"
    " = 'IMPORT_REIMPORT_CONTINUED' AND (reason IS NOT NULL AND reason IN "
    "('IMPOR_SEBELUMNYA_KELIRU', 'DIMINTA_DINAS'))) OR (action = 'IMPORT_COMMITTED' AND "
    "reason IS NULL) OR (action = 'IMPORT_CANCELLED' AND reason IS NULL) OR (action = "
    "'DUPLICATE_PAIR_MARKED' AND (reason IS NOT NULL AND reason IN ('NIK_DAN_USAHA_SAMA', "
    "'KONFIRMASI_LAPANGAN', 'PEMILIK_ATAU_JENIS_BERBEDA', 'INFORMASI_BELUM_CUKUP')))"
)
AUDIT_TARGET_CHECK = (
    "(action IN ('BUSINESS_CREATED', 'BUSINESS_UPDATED', 'STATUS_CHANGED', "
    "'DUPLICATE_CONTINUED') AND business_id IS NOT NULL AND revision_after IS NOT NULL AND "
    'import_batch_id IS NULL AND duplicate_review_id IS NULL) OR (action IN '
    "('IMPORT_UPLOADED', 'IMPORT_REIMPORT_CONTINUED', 'IMPORT_COMMITTED', 'IMPORT_CANCELLED')"
    ' AND import_batch_id IS NOT NULL AND business_id IS NULL AND duplicate_review_id IS '
    "NULL) OR (action IN ('DUPLICATE_PAIR_MARKED') AND duplicate_review_id IS NOT NULL AND "
    'business_id IS NULL AND import_batch_id IS NULL)'
)

# Cek lama yang dibuat ulang saat downgrade (0001 + 0003).
OLD_AUDIT_REASON_CHECK = (
    "(action = 'BUSINESS_CREATED' AND (reason IS NOT NULL AND reason IN "
    "('PENDATAAN_BARU', 'DATA_AWAL_SINTETIS'))) OR "
    "(action = 'BUSINESS_UPDATED' AND (reason IS NULL OR (reason IS NOT NULL AND reason IN "
    "('KOREKSI_ISIAN', 'PEMUTAKHIRAN_USAHA')))) OR "
    "(action = 'STATUS_CHANGED' AND (reason IS NOT NULL AND reason IN "
    "('KOREKSI_STATUS', 'PERUBAHAN_KEADAAN_USAHA'))) OR "
    "(action = 'DUPLICATE_CONTINUED' AND (reason IS NOT NULL AND reason IN "
    "('DUPLIKAT_DITINJAU')))"
)
OLD_MATCH_REASONS = (
    "cardinality(match_reasons) > 0 AND match_reasons <@ ARRAY['NIK_SAMA', 'NAMA_SAMA']::text[]"
)
OLD_EXPLANATION = r"explanation ~ '\S'"

NEW_MATCH_REASONS = (
    "cardinality(match_reasons) > 0 AND "
    "match_reasons <@ ARRAY['NIK_SAMA', 'NAMA_SAMA', 'NAMA_JENIS_SAMA']::text[]"
)
NEW_EXPLANATION = (
    r"(source = 'FORMULIR' AND explanation IS NOT NULL AND explanation ~ '\S') OR "
    "(source = 'IMPOR' AND continue_reason IS NOT NULL AND import_row_id IS NOT NULL)"
)

CAPITAL_ORIGINS = (
    "ISIAN",
    "IMPOR_ANGKA_SUMBER",
    "IMPOR_NORMALISASI",
    "IMPOR_KOREKSI_STAF",
    "IMPOR_DIKOSONGKAN_STAF",
    "IMPOR_KOSONG_SUMBER",
)
SCALE_VALUES = ("MIKRO", "KECIL", "MENENGAH", "DI_ATAS_MENENGAH", "BELUM_DAPAT_DITENTUKAN")
STAFF_STATUSES = ("BELUM_DITINJAU", "USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI")
MARKING_REASON_CHECK = (
    "(status = 'USAHA_SAMA' AND reason IN ('NIK_DAN_USAHA_SAMA', 'KONFIRMASI_LAPANGAN')) OR "
    "(status = 'USAHA_BERBEDA' AND reason IN ('PEMILIK_ATAU_JENIS_BERBEDA', "
    "'KONFIRMASI_LAPANGAN')) OR (status = 'BELUM_PASTI' AND reason = 'INFORMASI_BELUM_CUKUP')"
)


def _in(column: str, values: Sequence[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def identity_key(value: str | None) -> str | None:
    """Salinan beku `app.services.quality.identity_keys.identity_key` (R10)."""
    if not value:
        return None
    folded = unicodedata.normalize("NFKC", value).casefold()
    cleaned = re.sub(r"[\W_]+", "", folded)
    return cleaned or None


def _backfill_keys() -> None:
    conn = op.get_bind()
    for business_id, raw in conn.execute(
        sa.text("SELECT id, business_type_raw FROM businesses WHERE business_type_raw IS NOT NULL")
    ).all():
        conn.execute(
            sa.text("UPDATE businesses SET business_type_key = :k WHERE id = :id"),
            {"k": identity_key(raw), "id": business_id},
        )
    for business_id, raw in conn.execute(
        sa.text(
            "SELECT business_id, owner_name FROM business_identity WHERE owner_name IS NOT NULL"
        )
    ).all():
        conn.execute(
            sa.text("UPDATE business_identity SET owner_name_key = :k WHERE business_id = :id"),
            {"k": identity_key(raw), "id": business_id},
        )


def upgrade() -> None:
    op.create_table(
        "rule_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("version_label", sa.Text(), nullable=False),
        sa.Column("source_reference", sa.Text(), nullable=False),
        sa.Column("content", JSONB, nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("is_example", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('SKALA_USAHA', 'NORMALISASI_MODAL')", name=op.f("ck_rule_versions_kind_known")
        ),
        sa.CheckConstraint(
            "content_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_rule_versions_sha256_format")
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rule_versions"),
        sa.UniqueConstraint("kind", "version_label", name="uq_rule_versions_kind_version_label"),
    )
    op.create_index(
        "uq_rule_versions_active_kind",
        "rule_versions",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )

    op.create_table(
        "import_batches",
        sa.Column("id", UUID, nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=True),
        sa.Column("file_sha256", sa.CHAR(64), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sheets", JSONB, nullable=False),
        sa.Column("sheet_name", sa.Text(), nullable=True),
        sa.Column("header_row", sa.Integer(), nullable=True),
        sa.Column("header_columns", JSONB, nullable=True),
        sa.Column("mapping", JSONB, nullable=True),
        sa.Column("synonyms_version", sa.Text(), nullable=True),
        sa.Column("capital_rule_version_id", UUID, nullable=True),
        sa.Column("previous_batch_id", UUID, nullable=True),
        sa.Column("reimport_reason", sa.Text(), nullable=True),
        sa.Column("summary", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=True),
        sa.Column("uploaded_by", UUID, nullable=False),
        sa.Column("uploaded_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("preview_built_at", TS, nullable=True),
        sa.Column("committed_by", UUID, nullable=True),
        sa.Column("committed_at", TS, nullable=True),
        sa.Column("cancelled_by", UUID, nullable=True),
        sa.Column("cancelled_at", TS, nullable=True),
        sa.CheckConstraint(
            "status IN ('UNGGAHAN', 'PRATINJAU', 'DIKONFIRMASI', 'DIBATALKAN')",
            name=op.f("ck_import_batches_status_known"),
        ),
        sa.CheckConstraint(
            "file_size > 0 AND file_size <= 10485760",
            name=op.f("ck_import_batches_file_size_limit"),
        ),
        sa.CheckConstraint(
            "status IN ('UNGGAHAN', 'DIBATALKAN') OR sheet_name IS NOT NULL",
            name=op.f("ck_import_batches_sheet_required"),
        ),
        sa.CheckConstraint("header_row >= 1", name=op.f("ck_import_batches_header_row_positive")),
        sa.CheckConstraint(
            "(previous_batch_id IS NULL AND reimport_reason IS NULL) OR "
            "(previous_batch_id IS NOT NULL AND reimport_reason IS NOT NULL AND "
            "reimport_reason IN ('IMPOR_SEBELUMNYA_KELIRU', 'DIMINTA_DINAS'))",
            name=op.f("ck_import_batches_reimport_consistent"),
        ),
        sa.CheckConstraint(
            "(status = 'DIKONFIRMASI') = (committed_by IS NOT NULL AND committed_at IS NOT NULL "
            "AND created_count IS NOT NULL) AND (committed_by IS NULL) = (committed_at IS NULL)",
            name=op.f("ck_import_batches_committed_consistent"),
        ),
        sa.CheckConstraint(
            "(status = 'DIBATALKAN') = (cancelled_by IS NOT NULL AND cancelled_at IS NOT NULL) "
            "AND (cancelled_by IS NULL) = (cancelled_at IS NULL)",
            name=op.f("ck_import_batches_cancelled_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["capital_rule_version_id"], ["rule_versions.id"],
            name="fk_import_batches_capital_rule_version_id_rule_versions",
        ),
        sa.ForeignKeyConstraint(
            ["previous_batch_id"], ["import_batches.id"],
            name="fk_import_batches_previous_batch_id_import_batches",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name="fk_import_batches_uploaded_by_users"
        ),
        sa.ForeignKeyConstraint(
            ["committed_by"], ["users.id"], name="fk_import_batches_committed_by_users"
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by"], ["users.id"], name="fk_import_batches_cancelled_by_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_import_batches"),
    )
    op.create_index(
        "ix_import_batches_reimport",
        "import_batches",
        ["file_sha256", "sheet_name"],
        postgresql_where=sa.text("status = 'DIKONFIRMASI'"),
    )
    op.create_index("ix_import_batches_uploaded_at", "import_batches", ["uploaded_at"])

    op.create_table(
        "import_source_files",
        sa.Column("batch_id", UUID, nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.CHAR(64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["import_batches.id"],
            name="fk_import_source_files_batch_id_import_batches",
        ),
        sa.PrimaryKeyConstraint("batch_id", name="pk_import_source_files"),
    )

    op.create_table(
        "import_rows",
        sa.Column("id", UUID, nullable=False),
        sa.Column("batch_id", UUID, nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("source_no", sa.Text(), nullable=True),
        sa.Column("source_cells", JSONB, nullable=False),
        sa.Column("mapped_values", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("village_code", sa.Text(), nullable=True),
        sa.Column("district_code", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("findings", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("corrections", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column(
            "duplicate_matches", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("duplicate_decision", sa.Text(), nullable=True),
        sa.Column("duplicate_reason", sa.Text(), nullable=True),
        sa.Column("duplicate_decided_by", UUID, nullable=True),
        sa.Column("duplicate_decided_at", TS, nullable=True),
        sa.Column("excluded_by", UUID, nullable=True),
        sa.Column("excluded_at", TS, nullable=True),
        sa.Column("business_id", UUID, nullable=True),
        sa.CheckConstraint("row_number >= 1", name=op.f("ck_import_rows_row_number_positive")),
        sa.CheckConstraint(
            "status IN ('VALID', 'VALID_DENGAN_TEMUAN', 'BERMASALAH', 'DIKECUALIKAN')",
            name=op.f("ck_import_rows_status_known"),
        ),
        sa.CheckConstraint(
            "(duplicate_decision IS NULL AND duplicate_reason IS NULL) OR "
            "(duplicate_decision = 'KECUALIKAN' AND duplicate_reason IS NULL) OR "
            "(duplicate_decision = 'IMPOR_TERPISAH' AND duplicate_reason IS NOT NULL AND "
            "duplicate_reason IN "
            "('USAHA_BERBEDA_MENURUT_SUMBER', 'PERLU_PENINJAUAN_STAF'))",
            name=op.f("ck_import_rows_duplicate_decision_consistent"),
        ),
        sa.CheckConstraint(
            "(status = 'DIKECUALIKAN') = (excluded_by IS NOT NULL) "
            "AND (excluded_by IS NULL) = (excluded_at IS NULL)",
            name=op.f("ck_import_rows_excluded_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["import_batches.id"], name="fk_import_rows_batch_id_import_batches"
        ),
        sa.ForeignKeyConstraint(
            ["duplicate_decided_by"], ["users.id"],
            name="fk_import_rows_duplicate_decided_by_users",
        ),
        sa.ForeignKeyConstraint(
            ["excluded_by"], ["users.id"], name="fk_import_rows_excluded_by_users"
        ),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], name="fk_import_rows_business_id_businesses"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_import_rows"),
        sa.UniqueConstraint("batch_id", "row_number", name="uq_import_rows_batch_id_row_number"),
        sa.UniqueConstraint("business_id", name="uq_import_rows_business_id"),
    )
    op.create_index("ix_import_rows_batch_id_status", "import_rows", ["batch_id", "status"])

    # businesses
    op.add_column("businesses", sa.Column("import_batch_id", UUID, nullable=True))
    op.add_column("businesses", sa.Column("import_row_id", UUID, nullable=True))
    op.add_column(
        "businesses",
        sa.Column("import_incomplete", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("businesses", sa.Column("capital_source_text", sa.String(100), nullable=True))
    op.add_column("businesses", sa.Column("capital_origin", sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("capital_rule_version", sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("business_type_key", sa.Text(), nullable=True))
    for column in ("scale_by_capital", "scale_by_capital_reason", "scale_by_sales",
                   "scale_by_sales_reason"):
        op.add_column("businesses", sa.Column(column, sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("scale_rule_version_id", UUID, nullable=True))
    op.add_column("businesses", sa.Column("scale_computed_at", TS, nullable=True))
    op.add_column("businesses", sa.Column("scale_logic_version", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_businesses_import_batch_id_import_batches", "businesses", "import_batches",
        ["import_batch_id"], ["id"],
    )
    op.create_foreign_key(
        "fk_businesses_import_row_id_import_rows", "businesses", "import_rows",
        ["import_row_id"], ["id"],
    )
    op.create_foreign_key(
        "fk_businesses_scale_rule_version_id_rule_versions", "businesses", "rule_versions",
        ["scale_rule_version_id"], ["id"],
    )
    op.create_unique_constraint("uq_businesses_import_row_id", "businesses", ["import_row_id"])
    op.create_check_constraint(
        op.f("ck_businesses_import_origin_consistent"),
        "businesses",
        "(data_origin = 'IMPOR') = (import_row_id IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_businesses_capital_origin_known"),
        "businesses",
        _in("capital_origin", CAPITAL_ORIGINS),
    )
    for prefix, reasons in (
        ("scale_by_capital", ("MODAL_KOSONG",)),
        ("scale_by_sales", ("KISARAN_KOSONG", "KISARAN_MELINTASI_BATAS", "KISARAN_TIDAK_DIKENAL")),
    ):
        op.create_check_constraint(
            op.f(f"ck_businesses_{prefix}_known"), "businesses", _in(prefix, SCALE_VALUES)
        )
        op.create_check_constraint(
            op.f(f"ck_businesses_{prefix}_reason"),
            "businesses",
            f"({prefix} IS NOT DISTINCT FROM 'BELUM_DAPAT_DITENTUKAN') = "
            f"({prefix}_reason IS NOT NULL) AND "
            f"({prefix}_reason IS NULL OR {_in(prefix + '_reason', reasons)})",
        )
    op.create_check_constraint(
        op.f("ck_businesses_scale_version_pair"),
        "businesses",
        "(scale_rule_version_id IS NULL) = (scale_logic_version IS NULL)",
    )
    op.create_index(
        "ix_businesses_village_code_business_type_key",
        "businesses",
        ["village_code", "business_type_key"],
    )

    # business_identity
    op.add_column("business_identity", sa.Column("owner_name_key", sa.Text(), nullable=True))
    op.create_index(
        "ix_business_identity_owner_name_key", "business_identity", ["owner_name_key"]
    )

    # duplicate_reviews
    op.add_column(
        "duplicate_reviews",
        sa.Column("source", sa.Text(), server_default="FORMULIR", nullable=False),
    )
    op.add_column("duplicate_reviews", sa.Column("import_row_id", UUID, nullable=True))
    op.add_column("duplicate_reviews", sa.Column("continue_reason", sa.Text(), nullable=True))
    op.add_column(
        "duplicate_reviews",
        sa.Column("staff_status", sa.Text(), server_default="BELUM_DITINJAU", nullable=False),
    )
    op.add_column(
        "duplicate_reviews",
        sa.Column("staff_status_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("duplicate_reviews", sa.Column("staff_updated_at", TS, nullable=True))
    op.alter_column("duplicate_reviews", "explanation", existing_type=sa.String(500),
                    nullable=True)
    op.create_foreign_key(
        "fk_duplicate_reviews_import_row_id_import_rows", "duplicate_reviews", "import_rows",
        ["import_row_id"], ["id"],
    )
    op.drop_constraint(op.f("ck_duplicate_reviews_explanation_required"), "duplicate_reviews",
                       type_="check")
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_explanation_required"), "duplicate_reviews", NEW_EXPLANATION
    )
    op.drop_constraint(op.f("ck_duplicate_reviews_match_reasons_known"), "duplicate_reviews",
                       type_="check")
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_match_reasons_known"), "duplicate_reviews", NEW_MATCH_REASONS
    )
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_source_known"),
        "duplicate_reviews",
        "source IN ('FORMULIR', 'IMPOR')",
    )
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_continue_reason_known"),
        "duplicate_reviews",
        "continue_reason IS NULL OR "
        "continue_reason IN ('USAHA_BERBEDA_MENURUT_SUMBER', 'PERLU_PENINJAUAN_STAF')",
    )
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_staff_status_known"),
        "duplicate_reviews",
        _in("staff_status", STAFF_STATUSES) + " AND staff_status_version >= 0",
    )

    op.create_table(
        "duplicate_staff_markings",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("duplicate_review_id", UUID, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("decided_by", UUID, nullable=False),
        sa.Column("decided_at", TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "version >= 1", name=op.f("ck_duplicate_staff_markings_version_positive")
        ),
        sa.CheckConstraint(
            MARKING_REASON_CHECK, name=op.f("ck_duplicate_staff_markings_reason_matches_status")
        ),
        sa.ForeignKeyConstraint(
            ["duplicate_review_id"], ["duplicate_reviews.id"],
            name="fk_duplicate_staff_markings_review_id_duplicate_reviews",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], name="fk_duplicate_staff_markings_decided_by_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_duplicate_staff_markings"),
        sa.UniqueConstraint(
            "duplicate_review_id", "version",
            name="uq_duplicate_staff_markings_duplicate_review_id_version",
        ),
    )

    # audit_events
    op.alter_column("audit_events", "business_id", existing_type=UUID, nullable=True)
    op.alter_column("audit_events", "revision_after", existing_type=sa.Integer(), nullable=True)
    op.add_column("audit_events", sa.Column("import_batch_id", UUID, nullable=True))
    op.add_column("audit_events", sa.Column("duplicate_review_id", UUID, nullable=True))
    op.create_foreign_key(
        "fk_audit_events_import_batch_id_import_batches", "audit_events", "import_batches",
        ["import_batch_id"], ["id"],
    )
    op.create_foreign_key(
        "fk_audit_events_duplicate_review_id_duplicate_reviews", "audit_events",
        "duplicate_reviews", ["duplicate_review_id"], ["id"],
    )
    op.drop_constraint(op.f("ck_audit_events_reason_matches_action"), "audit_events",
                       type_="check")
    op.create_check_constraint(
        op.f("ck_audit_events_reason_matches_action"), "audit_events", AUDIT_REASON_CHECK
    )
    op.create_check_constraint(
        op.f("ck_audit_events_target_matches_action"), "audit_events", AUDIT_TARGET_CHECK
    )
    op.create_index("ix_audit_events_import_batch_id", "audit_events", ["import_batch_id"])

    _backfill_keys()


def downgrade() -> None:
    op.drop_index("ix_audit_events_import_batch_id", table_name="audit_events")
    op.drop_constraint(op.f("ck_audit_events_target_matches_action"), "audit_events",
                       type_="check")
    op.drop_constraint(op.f("ck_audit_events_reason_matches_action"), "audit_events",
                       type_="check")
    op.create_check_constraint(
        op.f("ck_audit_events_reason_matches_action"), "audit_events", OLD_AUDIT_REASON_CHECK
    )
    op.drop_constraint("fk_audit_events_duplicate_review_id_duplicate_reviews", "audit_events",
                       type_="foreignkey")
    op.drop_constraint("fk_audit_events_import_batch_id_import_batches", "audit_events",
                       type_="foreignkey")
    op.drop_column("audit_events", "duplicate_review_id")
    op.drop_column("audit_events", "import_batch_id")
    op.alter_column("audit_events", "revision_after", existing_type=sa.Integer(), nullable=False)
    op.alter_column("audit_events", "business_id", existing_type=UUID, nullable=False)

    op.drop_table("duplicate_staff_markings")

    for name in ("staff_status_known", "continue_reason_known", "source_known"):
        op.drop_constraint(op.f(f"ck_duplicate_reviews_{name}"), "duplicate_reviews",
                           type_="check")
    op.drop_constraint(op.f("ck_duplicate_reviews_match_reasons_known"), "duplicate_reviews",
                       type_="check")
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_match_reasons_known"), "duplicate_reviews", OLD_MATCH_REASONS
    )
    op.drop_constraint(op.f("ck_duplicate_reviews_explanation_required"), "duplicate_reviews",
                       type_="check")
    op.create_check_constraint(
        op.f("ck_duplicate_reviews_explanation_required"), "duplicate_reviews", OLD_EXPLANATION
    )
    op.drop_constraint("fk_duplicate_reviews_import_row_id_import_rows", "duplicate_reviews",
                       type_="foreignkey")
    op.alter_column("duplicate_reviews", "explanation", existing_type=sa.String(500),
                    nullable=False)
    for column in ("staff_updated_at", "staff_status_version", "staff_status", "continue_reason",
                   "import_row_id", "source"):
        op.drop_column("duplicate_reviews", column)

    op.drop_index("ix_business_identity_owner_name_key", table_name="business_identity")
    op.drop_column("business_identity", "owner_name_key")

    op.drop_index("ix_businesses_village_code_business_type_key", table_name="businesses")
    for name in ("scale_version_pair", "scale_by_sales_reason", "scale_by_sales_known",
                 "scale_by_capital_reason", "scale_by_capital_known", "capital_origin_known",
                 "import_origin_consistent"):
        op.drop_constraint(op.f(f"ck_businesses_{name}"), "businesses", type_="check")
    op.drop_constraint("uq_businesses_import_row_id", "businesses", type_="unique")
    for name in ("fk_businesses_scale_rule_version_id_rule_versions",
                 "fk_businesses_import_row_id_import_rows",
                 "fk_businesses_import_batch_id_import_batches"):
        op.drop_constraint(name, "businesses", type_="foreignkey")
    for column in ("scale_logic_version", "scale_computed_at", "scale_rule_version_id",
                   "scale_by_sales_reason", "scale_by_sales", "scale_by_capital_reason",
                   "scale_by_capital", "business_type_key", "capital_rule_version",
                   "capital_origin", "capital_source_text", "import_incomplete",
                   "import_row_id", "import_batch_id"):
        op.drop_column("businesses", column)

    op.drop_table("import_rows")
    op.drop_table("import_source_files")
    op.drop_index("ix_import_batches_uploaded_at", table_name="import_batches")
    op.drop_index("ix_import_batches_reimport", table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_index("uq_rule_versions_active_kind", table_name="rule_versions")
    op.drop_table("rule_versions")
