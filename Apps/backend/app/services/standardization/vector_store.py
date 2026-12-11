"""Penyimpanan vektor KBLI (research R1, KT-126).

Fase 2 (T028) berisi deteksi `VECTOR_BACKEND`; Fase 5 (T080) menambahkan pencarian kosinus eksak.

- `pgvector`: ekstensi `vector` terpasang di basis data; kueri memakai
  `CAST(embedding AS vector) <=> CAST(:q AS vector)` (eksak, tanpa indeks ANN).
- `python`: ekstensi tidak ada (mis. Laragon); kosinus dihitung di Python atas vektor `real[]` yang
  sama. Mode research menolak backend ini untuk grid P1/P2a/P2b `HIBRIDA` (`research_guard`).

Kedua jalur mengembalikan `(kode, skor kosinus)` berurutan skor menurun, seri menurut kode menaik.
"""

import math
import uuid
from collections.abc import Sequence
from typing import Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

VectorBackend = Literal["pgvector", "python"]

# Vektor per indeks di memori (jalur python). `kbli_embeddings` append-only dan ID indeks baru
# untuk setiap isi berbeda, sehingga cache per ID tidak pernah basi.
_VECTOR_CACHE: dict[uuid.UUID, list[tuple[str, list[float], float]]] = {}
_CACHE_LIMIT = 4

_PGVECTOR_SQL = text(
    """
    SELECT e.code, 1 - (CAST(k.embedding AS vector) <=> CAST(:q AS vector)) AS score
    FROM kbli_embeddings k
    JOIN kbli_entries e ON e.id = k.entry_id
    WHERE k.index_id = :index_id
    ORDER BY CAST(k.embedding AS vector) <=> CAST(:q AS vector), e.code
    LIMIT :limit
    """
)
_LOAD_SQL = text(
    """
    SELECT e.code, k.embedding
    FROM kbli_embeddings k
    JOIN kbli_entries e ON e.id = k.entry_id
    WHERE k.index_id = :index_id
    ORDER BY e.code
    """
)


def _vectors(session: Session, index_id: uuid.UUID) -> list[tuple[str, list[float], float]]:
    cached = _VECTOR_CACHE.get(index_id)
    if cached is None:
        rows = session.execute(_LOAD_SQL, {"index_id": index_id}).all()
        cached = [
            (code, list(vec), math.sqrt(sum(v * v for v in vec))) for code, vec in rows
        ]
        if len(_VECTOR_CACHE) >= _CACHE_LIMIT:
            _VECTOR_CACHE.clear()
        _VECTOR_CACHE[index_id] = cached
    return cached


def cosine_search(
    session: Session,
    index_id: uuid.UUID,
    query: Sequence[float],
    *,
    limit: int,
    backend: VectorBackend,
) -> list[tuple[str, float]]:
    """`limit` kelompok terdekat menurut kosinus. Vektor kueri nol → daftar kosong."""
    q_norm = math.sqrt(sum(v * v for v in query))
    if q_norm == 0.0 or limit <= 0:
        return []
    if backend == "pgvector":
        literal = "[" + ",".join(repr(float(v)) for v in query) + "]"
        rows = session.execute(
            _PGVECTOR_SQL, {"q": literal, "index_id": index_id, "limit": limit}
        ).all()
        return [(code, float(score)) for code, score in rows]
    if backend != "python":
        raise ValueError(f"VECTOR_BACKEND tidak dikenal: {backend}")
    scored: list[tuple[str, float]] = []
    for code, vec, norm in _vectors(session, index_id):
        if norm == 0.0:
            continue
        dot = sum(a * b for a, b in zip(vec, query, strict=True))
        scored.append((code, dot / (norm * q_norm)))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored[:limit]


def detect_vector_backend(session: Session) -> VectorBackend:
    """`pgvector` bila ekstensi `vector` terpasang (`pg_extension`), selain itu `python`."""
    installed = session.scalar(
        text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
    )
    return "pgvector" if installed else "python"
