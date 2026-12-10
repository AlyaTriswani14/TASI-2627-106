"""dev_manifests, benchmark_runs, benchmark_record_results, model_calls (data-model 003 §6–§9).

Rujukan: research R14–R17, KT-139–KT-142. Isi record manifest dan konteks nama tidak pernah
disimpan; hasil per record hanya memuat ID pseudonim dan payload tersamar.
`benchmark_record_results` dan `model_calls` append-only; `dev_manifests` hanya `is_active` yang
boleh berubah; `benchmark_runs` beku sejak insert kecuali status/kemajuan sampai status final
(trigger 0008).
Constraint lengkap ada di migrasi 0007; di sini hanya yang dipakai aplikasi untuk penamaan.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

MANIFEST_KINDS = ("PENGEMBANGAN", "DAFTAR_ID_UJI")
MANIFEST_DIRECTORY_KEYS = ("synthetic", "benchmark-local")
RUN_STATUSES = ("ANTRE", "BERJALAN", "SELESAI", "GAGAL", "DITOLAK")
FINAL_RUN_STATUSES = ("SELESAI", "GAGAL", "DITOLAK")
SIMULATION_LABEL = "simulasi/sintetis — bukan hasil penelitian"
CALL_KINDS = ("UTAMA", "ULANGAN", "SAMPEL_KONSISTENSI", "RETRY", "EMBEDDING_KUERI")
CALL_STATUSES = ("BERHASIL", "GAGAL", "TIMEOUT", "DITOLAK_PEMERIKSAAN")


class DevManifest(Base):
    __tablename__ = "dev_manifests"
    __table_args__ = (
        CheckConstraint("kind IN ('PENGEMBANGAN', 'DAFTAR_ID_UJI')", name="kind_known"),
        CheckConstraint(r"filename ~ '^[A-Za-z0-9._-]+\.json$' AND filename <> '.json'",
                        name="filename_format"),
        # Satu daftar ID uji aktif sekaligus.
        Index("uq_dev_manifests_active_test_list", text("(true)"), unique=True,
              postgresql_where=text("kind = 'DAFTAR_ID_UJI' AND is_active")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text)
    # Nama berkas saja; folder ditentukan `directory_key` (bukan path absolut).
    filename: Mapped[str] = mapped_column(Text)
    directory_key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(Text)
    record_count: Mapped[int] = mapped_column(Integer)
    dataset_label: Mapped[str] = mapped_column(Text)
    labels_available: Mapped[bool | None] = mapped_column(Boolean)
    warnings: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    registered_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    is_active: Mapped[bool] = mapped_column(Boolean)


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    __table_args__ = (
        UniqueConstraint("created_by", "idempotency_key"),
        CheckConstraint(
            "status IN ('ANTRE', 'BERJALAN', 'SELESAI', 'GAGAL', 'DITOLAK')",
            name="status_known",
        ),
        # Paling banyak satu run berjalan (R15).
        Index("uq_benchmark_runs_single_running", text("(true)"), unique=True,
              postgresql_where=text("status = 'BERJALAN'")),
        Index("ix_benchmark_runs_status_created_at", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    status: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text)
    config: Mapped[dict] = mapped_column(JSONB)
    config_sha256: Mapped[str] = mapped_column(Text)
    manifest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dev_manifests.id"))
    manifest_sha256: Mapped[str] = mapped_column(Text)
    test_id_list_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dev_manifests.id"))
    run_manifest: Mapped[dict] = mapped_column(JSONB)
    is_simulated: Mapped[bool] = mapped_column(Boolean)
    simulation_label: Mapped[str | None] = mapped_column(Text)
    rejection_reasons: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    error_summary: Mapped[str | None] = mapped_column(Text)
    progress_done: Mapped[int] = mapped_column(Integer, server_default="0")
    progress_total: Mapped[int] = mapped_column(Integer, server_default="0")
    summary: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class BenchmarkRecordResult(Base):
    __tablename__ = "benchmark_record_results"
    __table_args__ = (UniqueConstraint("run_id", "config_key", "record_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("benchmark_runs.id"))
    config_key: Mapped[str] = mapped_column(Text)
    # ID pseudonim dari manifest.
    record_id: Mapped[str] = mapped_column(Text)
    # Payload tersamar (R10); jumlah penyamaran tanpa nilai.
    payload: Mapped[dict] = mapped_column(JSONB)
    masking_counts: Mapped[dict] = mapped_column(JSONB)
    retrieval_status: Mapped[str] = mapped_column(Text)
    candidates: Mapped[list] = mapped_column(JSONB)
    raw_output: Mapped[str | None] = mapped_column(Text)
    raw_output_masking_counts: Mapped[dict] = mapped_column(JSONB)
    violations: Mapped[list] = mapped_column(JSONB)
    predicted_class: Mapped[str | None] = mapped_column(Text)
    predicted_major_group: Mapped[str | None] = mapped_column(Text)
    output_status: Mapped[str | None] = mapped_column(Text)
    is_abstain: Mapped[bool] = mapped_column(Boolean)
    label_major_group: Mapped[str | None] = mapped_column(Text)
    label_class: Mapped[str | None] = mapped_column(Text)
    exclusion_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModelCall(Base):
    """Log pemanggilan model (FR-036). Tanpa kolom payload atau prompt utuh."""

    __tablename__ = "model_calls"
    __table_args__ = (
        CheckConstraint(
            "(tokens_in IS NOT NULL AND tokens_out IS NOT NULL) OR token_null_reason IS NOT NULL",
            name="token_null_reason",
        ),
        CheckConstraint("cost IS NOT NULL OR cost_null_reason IS NOT NULL",
                        name="cost_null_reason"),
        CheckConstraint("cache_used = false", name="cache_not_used"),
        Index("ix_model_calls_run_id", "run_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("benchmark_runs.id"))
    record_id: Mapped[str | None] = mapped_column(Text)
    config_key: Mapped[str | None] = mapped_column(Text)
    call_kind: Mapped[str] = mapped_column(Text)
    attempt: Mapped[int] = mapped_column(Integer)
    sample_index: Mapped[int | None] = mapped_column(Integer)
    adapter_kind: Mapped[str] = mapped_column(Text)
    adapter_name: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    # Temperatur, timeout, dan parameter lain; tanpa kredensial.
    params: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    token_null_reason: Mapped[str | None] = mapped_column(Text)
    cost: Mapped[Decimal | None] = mapped_column(Numeric)
    cost_currency: Mapped[str | None] = mapped_column(Text)
    tariff_ref: Mapped[str | None] = mapped_column(Text)
    cost_null_reason: Mapped[str | None] = mapped_column(Text)
    cache_used: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
