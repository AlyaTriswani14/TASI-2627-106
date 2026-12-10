"""retrieval_indexes dan kbli_embeddings (data-model 003 §4; research R1, R7, R8; KT-126).

Embedding disimpan sebagai `real[]` di semua lingkungan. Ekstensi `vector`, bila ada, hanya dipakai
saat kueri. Dimensi tetap 256 selama hanya `simulasi-hash-v1` yang ada (CHECK migrasi 0007).
`kbli_embeddings` append-only (trigger 0008).
"""

import uuid
from datetime import datetime

from sqlalchemy import REAL, Boolean, CheckConstraint, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy import func as sa_func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

EMBEDDING_DIM = 256
INDEX_KINDS = ("BM25", "EMBEDDING")


class RetrievalIndex(Base):
    __tablename__ = "retrieval_indexes"
    __table_args__ = (
        UniqueConstraint("kind", "kbli_version_id", "normalizer_version", "content_sha256",
                         name="uq_retrieval_indexes_content"),
        CheckConstraint("kind IN ('BM25', 'EMBEDDING')", name="kind_known"),
        CheckConstraint(
            "kind <> 'EMBEDDING' OR (embedding_model_name IS NOT NULL "
            "AND embedding_model_version IS NOT NULL)",
            name="embedding_model_required",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text)
    kbli_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reference_versions.id"))
    normalizer_version: Mapped[str] = mapped_column(Text)
    # BM25: {k1, b}; embedding: {dim}.
    params: Mapped[dict] = mapped_column(JSONB)
    indexed_text_sha256: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str] = mapped_column(Text)
    embedding_model_name: Mapped[str | None] = mapped_column(Text)
    embedding_model_version: Mapped[str | None] = mapped_column(Text)
    is_simulated: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sa_func.now()
    )


class KbliEmbedding(Base):
    __tablename__ = "kbli_embeddings"
    __table_args__ = (
        CheckConstraint(
            "array_ndims(embedding) = 1 AND COALESCE(array_length(embedding, 1), 0) = 256 "
            "AND array_position(embedding, NULL) IS NULL",
            name="embedding_dim",
        ),
    )

    index_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("retrieval_indexes.id"), primary_key=True
    )
    entry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("kbli_entries.id"), primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(ARRAY(REAL))
