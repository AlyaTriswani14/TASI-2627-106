"""Skema fitur 001: wilayah, pengguna, usaha, identitas, revisi, audit, duplikat, draf, idempotensi.

Ditulis manual mengikuti app/models (data-model.md) karena basis data belum dapat dijalankan saat
penulisan; kecocokan dengan model diperiksa dengan `alembic check` setelah `upgrade head`.
Tanpa ekstensi `vector` (research R2).

Revision ID: 0001_skema_fitur_001
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_skema_fitur_001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
TS = sa.DateTime(timezone=True)
ENUMS = ("user_role", "operational_status", "data_origin", "audit_action", "audit_actor_kind")

# Pasangan action/reason (data-model.md kebijakan audit; constitution v2.1.0). Dibekukan di sini;
# sama dengan app.models.audit._reason_check_sql() saat migrasi ditulis.
AUDIT_REASON_CHECK = (
    "(action = 'BUSINESS_CREATED' AND (reason IS NOT NULL AND reason IN "
    "('PENDATAAN_BARU', 'DATA_AWAL_SINTETIS'))) OR "
    "(action = 'BUSINESS_UPDATED' AND (reason IS NULL OR (reason IS NOT NULL AND reason IN "
    "('KOREKSI_ISIAN', 'PEMUTAKHIRAN_USAHA')))) OR "
    "(action = 'STATUS_CHANGED' AND (reason IS NOT NULL AND reason IN "
    "('KOREKSI_STATUS', 'PERUBAHAN_KEADAAN_USAHA'))) OR "
    "(action = 'DUPLICATE_CONTINUED' AND (reason IS NOT NULL AND reason IN "
    "('DUPLIKAT_DITINJAU')))"
)


def upgrade() -> None:
    op.create_table(
        "reference_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("version_label", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("is_example", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("loaded_at", TS, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_reference_versions"),
    )
    op.create_index(
        "uq_reference_versions_active_kind",
        "reference_versions",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )

    op.create_table(
        "districts",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("reference_version_id", UUID, nullable=False),
        sa.CheckConstraint(
            r"code ~ '^\d{2}\.\d{2}\.\d{2}$'", name=op.f("ck_districts_code_format")
        ),
        sa.ForeignKeyConstraint(
            ["reference_version_id"],
            ["reference_versions.id"],
            name="fk_districts_reference_version_id_reference_versions",
        ),
        sa.PrimaryKeyConstraint("code", name="pk_districts"),
    )

    op.create_table(
        "villages",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("district_code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("reference_version_id", UUID, nullable=False),
        sa.CheckConstraint(
            r"code ~ '^\d{2}\.\d{2}\.\d{2}\.\d{4}$'", name=op.f("ck_villages_code_format")
        ),
        sa.ForeignKeyConstraint(
            ["district_code"], ["districts.code"], name="fk_villages_district_code_districts"
        ),
        sa.ForeignKeyConstraint(
            ["reference_version_id"],
            ["reference_versions.id"],
            name="fk_villages_reference_version_id_reference_versions",
        ),
        sa.PrimaryKeyConstraint("code", name="pk_villages"),
        sa.UniqueConstraint("code", "district_code", name="uq_villages_code_district_code"),
    )

    op.create_table(
        "users",
        sa.Column("id", UUID, nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "role",
            sa.Enum("OPERATOR_DESA", "STAF_DINAS", "PIMPINAN", name="user_role"),
            nullable=False,
        ),
        sa.Column("village_code", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("username = lower(username)", name=op.f("ck_users_username_lowercase")),
        sa.CheckConstraint(
            "village_code IS NULL OR role = 'OPERATOR_DESA'",
            name=op.f("ck_users_village_only_operator"),
        ),
        sa.ForeignKeyConstraint(
            ["village_code"], ["villages.code"], name="fk_users_village_code_villages"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("revoked_at", TS, nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_sessions_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_user_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )

    op.create_table(
        "businesses",
        sa.Column("id", UUID, nullable=False),
        sa.Column("district_code", sa.Text(), nullable=False),
        sa.Column("village_code", sa.Text(), nullable=False),
        sa.Column("business_name", sa.String(150), nullable=True),
        sa.Column("business_name_norm", sa.Text(), nullable=True),
        sa.Column("business_type_raw", sa.String(200), nullable=True),
        sa.Column("main_product_description", sa.String(1000), nullable=True),
        sa.Column("years_operating", sa.Integer(), nullable=True),
        sa.Column("capital_idr", sa.BigInteger(), nullable=True),
        sa.Column("annual_sales_band", sa.Text(), nullable=True),
        sa.Column("has_nib", sa.Boolean(), nullable=True),
        sa.Column("nib", sa.String(13), nullable=True),
        sa.Column("has_pirt", sa.Boolean(), nullable=True),
        sa.Column("has_halal", sa.Boolean(), nullable=True),
        sa.Column(
            "marketing_channels",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "training_history",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "operational_status",
            sa.Enum("AKTIF", "BERHENTI", "PINDAH", name="operational_status"),
            server_default="AKTIF",
            nullable=False,
        ),
        sa.Column(
            "data_origin",
            sa.Enum("ISIAN_FORMULIR", "DATA_AWAL_SINTETIS", name="data_origin"),
            nullable=False,
        ),
        sa.Column("standardization_status", sa.Text(), server_default="SIMULASI", nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", UUID, nullable=True),
        sa.Column("updated_at", TS, nullable=True),
        sa.Column("updated_by", UUID, nullable=True),
        sa.Column("last_verified_at", TS, nullable=True),
        sa.Column("verified_by", UUID, nullable=True),
        sa.CheckConstraint(
            "years_operating >= 0", name=op.f("ck_businesses_years_operating_nonnegative")
        ),
        sa.CheckConstraint("capital_idr >= 0", name=op.f("ck_businesses_capital_idr_nonnegative")),
        sa.CheckConstraint(r"nib ~ '^\d{13}$'", name=op.f("ck_businesses_nib_format")),
        sa.CheckConstraint(
            "NOT (has_nib = false AND nib IS NOT NULL)", name=op.f("ck_businesses_nib_consistent")
        ),
        sa.CheckConstraint(
            "standardization_status = 'SIMULASI'",
            name=op.f("ck_businesses_standardization_simulasi"),
        ),
        sa.CheckConstraint(
            "created_by IS NOT NULL OR data_origin = 'DATA_AWAL_SINTETIS'",
            name=op.f("ck_businesses_created_by_or_seed"),
        ),
        sa.ForeignKeyConstraint(
            ["village_code", "district_code"],
            ["villages.code", "villages.district_code"],
            name="fk_businesses_village_district_villages",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_businesses_created_by_users"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_businesses_updated_by_users"
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"], ["users.id"], name="fk_businesses_verified_by_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_businesses"),
    )
    op.create_index(
        "ix_businesses_village_code_business_name_norm",
        "businesses",
        ["village_code", "business_name_norm"],
    )

    op.create_table(
        "business_identity",
        sa.Column("business_id", UUID, nullable=False),
        sa.Column("owner_name", sa.String(150), nullable=True),
        sa.Column("owner_name_norm", sa.Text(), nullable=True),
        sa.Column("nik", sa.String(16), nullable=True),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("address", sa.String(500), nullable=True),
        sa.CheckConstraint(r"nik ~ '^\d{16}$'", name=op.f("ck_business_identity_nik_format")),
        sa.CheckConstraint(r"phone ~ '^\+?\d+$'", name=op.f("ck_business_identity_phone_format")),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], name="fk_business_identity_business_id_businesses"
        ),
        sa.PrimaryKeyConstraint("business_id", name="pk_business_identity"),
    )
    op.create_index("ix_business_identity_nik", "business_identity", ["nik"])

    op.create_table(
        "business_revisions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("business_id", UUID, nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("business_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("identity_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", UUID, nullable=True),
        sa.CheckConstraint(
            "created_by IS NOT NULL OR (revision = 1 AND "
            "business_snapshot->>'data_origin' = 'DATA_AWAL_SINTETIS')",
            name=op.f("ck_business_revisions_created_by_or_seed"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name="fk_business_revisions_business_id_businesses",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_business_revisions_created_by_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_business_revisions"),
        sa.UniqueConstraint(
            "business_id", "revision", name="uq_business_revisions_business_id_revision"
        ),
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("business_id", UUID, nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                "BUSINESS_CREATED",
                "BUSINESS_UPDATED",
                "STATUS_CHANGED",
                "DUPLICATE_CONTINUED",
                name="audit_action",
            ),
            nullable=False,
        ),
        sa.Column(
            "actor_kind",
            sa.Enum("PENGGUNA", "SISTEM_DATA_AWAL", name="audit_actor_kind"),
            nullable=False,
        ),
        sa.Column("actor_user_id", UUID, nullable=True),
        sa.Column("occurred_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("revision_before", sa.Integer(), nullable=True),
        sa.Column("revision_after", sa.Integer(), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(actor_kind = 'PENGGUNA' AND actor_user_id IS NOT NULL) OR "
            "(actor_kind = 'SISTEM_DATA_AWAL' AND actor_user_id IS NULL)",
            name=op.f("ck_audit_events_actor_consistent"),
        ),
        sa.CheckConstraint(
            "actor_kind <> 'SISTEM_DATA_AWAL' OR action = 'BUSINESS_CREATED'",
            name=op.f("ck_audit_events_system_actor_only_created"),
        ),
        sa.CheckConstraint(AUDIT_REASON_CHECK, name=op.f("ck_audit_events_reason_matches_action")),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], name="fk_audit_events_business_id_businesses"
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name="fk_audit_events_actor_user_id_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_events"),
    )

    op.create_table(
        "duplicate_reviews",
        sa.Column("id", UUID, nullable=False),
        sa.Column("business_id", UUID, nullable=False),
        sa.Column("candidate_business_id", UUID, nullable=False),
        sa.Column("match_reasons", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("explanation", sa.String(500), nullable=False),
        sa.Column("decided_by", UUID, nullable=False),
        sa.Column("decided_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("business_revision", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "cardinality(match_reasons) > 0 AND "
            "match_reasons <@ ARRAY['NIK_SAMA', 'NAMA_SAMA']::text[]",
            name=op.f("ck_duplicate_reviews_match_reasons_known"),
        ),
        sa.CheckConstraint(
            "decision = 'LANJUT'", name=op.f("ck_duplicate_reviews_decision_lanjut")
        ),
        sa.CheckConstraint(
            "btrim(explanation) <> ''", name=op.f("ck_duplicate_reviews_explanation_required")
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name="fk_duplicate_reviews_business_id_businesses",
        ),
        sa.ForeignKeyConstraint(
            ["candidate_business_id"],
            ["businesses.id"],
            name="fk_duplicate_reviews_candidate_business_id_businesses",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], name="fk_duplicate_reviews_decided_by_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_duplicate_reviews"),
        sa.UniqueConstraint(
            "business_id",
            "candidate_business_id",
            name="uq_duplicate_reviews_business_id_candidate_business_id",
        ),
    )

    op.create_table(
        "form_drafts",
        sa.Column("id", UUID, nullable=False),
        sa.Column("owner_user_id", UUID, nullable=False),
        sa.Column("village_code", sa.Text(), nullable=False),
        sa.Column("business_id", UUID, nullable=True),
        sa.Column("base_revision", sa.Integer(), nullable=True),
        sa.Column(
            "business_payload",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "identity_payload",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"], ["users.id"], name="fk_form_drafts_owner_user_id_users"
        ),
        sa.ForeignKeyConstraint(
            ["village_code"], ["villages.code"], name="fk_form_drafts_village_code_villages"
        ),
        sa.ForeignKeyConstraint(
            ["business_id"], ["businesses.id"], name="fk_form_drafts_business_id_businesses"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_form_drafts"),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("key", UUID, nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("resource_id", UUID, nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_idempotency_keys_user_id_users"
        ),
        sa.PrimaryKeyConstraint("user_id", "key", name="pk_idempotency_keys"),
    )


def downgrade() -> None:
    for table in (
        "idempotency_keys",
        "form_drafts",
        "duplicate_reviews",
        "audit_events",
        "business_revisions",
        "business_identity",
        "businesses",
        "user_sessions",
        "users",
        "villages",
        "districts",
        "reference_versions",
    ):
        op.drop_table(table)
    for enum_name in ENUMS:
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)
