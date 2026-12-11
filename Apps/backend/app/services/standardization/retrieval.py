"""Retrieval hibrida KBLI (fitur 003 T082; research R9, KT-134; FR-018–FR-022, SC-007).

Masukan adalah payload yang **sudah** disamarkan (`masking.MaskedPayload`). Teks kueri dibentuk
dari `jenis_usaha` + `deskripsi_produk` (penanda `[DISAMARKAN]` dibuang, lalu `teks-v1`); nama
kecamatan tetap di payload tetapi tidak ikut kueri (KT-162).

- Setiap metode mengambil `pool_size` teratas (bawaan 100).
- RRF (bawaan): Σ 1/(c + rank), `c = 60`.
- Linear: skor tiap metode dinormalisasi min–max di dalam pool, `w·bm25 + (1 − w)·embedding`
  (`w` bawaan 0,5); kandidat yang tidak muncul pada satu metode bernilai 0 untuk metode itu.
- Seri diputus menurut kode menaik; keluaran `k ∈ {5, 10, 20}` kandidat.
- `BM25_SAJA`: embedding tidak dijalankan; status embedding setiap kandidat `TIDAK_DIJALANKAN`.
- Payload kosong setelah penyamaran → `KANDIDAT_KOSONG` dengan alasan, bukan kandidat acak.
- Indeks yang tidak sepasang dengan versi kamus yang diminta → `RetrievalRejected`
  (`INDEKS_TIDAK_SEPASANG`, FR-021).

Di Fase 5 retrieval dipanggil dari uji; pemanggilan lewat run (dengan log ber-ID run) di Fase 6.
"""

import time
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.models.retrieval import RetrievalIndex
from app.services.standardization import (
    bm25,
    build_indexes,
    embedding,
    masking,
    research_guard,
    text_normalizer,
)
from app.services.standardization.vector_store import VectorBackend, cosine_search

K_VALUES = (5, 10, 20)
FUSION_METHODS = ("RRF", "LINEAR")
RETRIEVAL_MODES = ("HIBRIDA", "BM25_SAJA")
QUERY_FIELDS = ("jenis_usaha", "deskripsi_produk")
STATUS_OK = "OK"
STATUS_EMPTY = "KANDIDAT_KOSONG"
EMPTY_REASON = {
    "code": "PAYLOAD_KOSONG",
    "message": "Teks jenis usaha dan deskripsi produk kosong setelah penyamaran dan normalisasi; "
               "retrieval tidak dijalankan.",
}
NO_MATCH_REASON = {
    "code": "TIDAK_ADA_KECOCOKAN",
    "message": "Tidak ada kelompok KBLI yang cocok dengan teks kueri pada metode yang dijalankan.",
}
APPEARED, NOT_APPEARED, NOT_RUN = "MUNCUL", "TIDAK_MUNCUL", "TIDAK_DIJALANKAN"


@dataclass(frozen=True)
class RetrievalConfig:
    k: int = 10
    fusion_method: str = "RRF"
    rrf_c: int = 60
    linear_weight_bm25: float = 0.5
    pool_size: int = 100
    retrieval_mode: str = "HIBRIDA"

    def __post_init__(self) -> None:
        if self.k not in K_VALUES:
            raise ValueError("k harus 5, 10, atau 20.")
        if self.fusion_method not in FUSION_METHODS:
            raise ValueError("Metode fusi harus RRF atau LINEAR.")
        if self.retrieval_mode not in RETRIEVAL_MODES:
            raise ValueError("Mode retrieval harus HIBRIDA atau BM25_SAJA.")
        if self.pool_size < self.k:
            raise ValueError("pool_size tidak boleh lebih kecil dari k.")
        if self.rrf_c <= 0:
            raise ValueError("Konstanta RRF harus positif.")
        if not 0.0 <= self.linear_weight_bm25 <= 1.0:
            raise ValueError("Bobot BM25 fusi linear harus di antara 0 dan 1.")

    def fusion_params(self) -> dict[str, Any]:
        if self.fusion_method == "RRF":
            return {"method": "RRF", "rrf_c": self.rrf_c, "pool_size": self.pool_size}
        return {"method": "LINEAR", "linear_weight_bm25": self.linear_weight_bm25,
                "pool_size": self.pool_size}


@dataclass(frozen=True)
class Candidate:
    rank: int
    code: str
    fused_score: float
    bm25_rank: int | None
    bm25_score: float | None
    bm25_status: str
    embedding_rank: int | None
    embedding_score: float | None
    embedding_status: str
    title: str | None = None


@dataclass
class RetrievalResult:
    status: str
    candidates: list[Candidate]
    metadata: dict[str, Any]
    reason: dict[str, str] | None = None
    # Teks kueri ternormalisasi (sudah tersamar); untuk pemeriksaan privasi, tidak dicatat di log.
    query_text: str = field(default="", repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "candidates": [
                {k: v for k, v in asdict(c).items()} for c in self.candidates
            ],
            "metadata": self.metadata,
        }


class RetrievalRejected(Exception):
    def __init__(self, reasons: list[dict[str, str]]) -> None:
        super().__init__("; ".join(r["code"] for r in reasons))
        self.reasons = reasons


def _normalized(hits: Sequence[tuple[str, float]]) -> dict[str, float]:
    if not hits:
        return {}
    scores = [s for _, s in hits]
    low, high = min(scores), max(scores)
    if high == low:
        return {code: 1.0 for code, _ in hits}
    return {code: (s - low) / (high - low) for code, s in hits}


def fuse(
    bm25_hits: Sequence[tuple[str, float]] | None,
    embedding_hits: Sequence[tuple[str, float]] | None,
    config: RetrievalConfig,
) -> list[Candidate]:
    """Gabungkan dua daftar berperingkat (skor menurun). `None` = metode tidak dijalankan."""
    methods: dict[str, list[tuple[str, float]] | None] = {
        "bm25": list(bm25_hits)[: config.pool_size] if bm25_hits is not None else None,
        "embedding": (list(embedding_hits)[: config.pool_size]
                      if embedding_hits is not None else None),
    }
    ranks = {m: ({code: i + 1 for i, (code, _) in enumerate(h)} if h is not None else None)
             for m, h in methods.items()}
    raw = {m: (dict(h) if h is not None else None) for m, h in methods.items()}
    codes = sorted({code for h in methods.values() if h for code, _ in h})

    fused: dict[str, float] = {}
    if config.fusion_method == "RRF":
        for code in codes:
            fused[code] = sum(
                1.0 / (config.rrf_c + r[code]) for r in ranks.values() if r and code in r
            )
    else:
        norm = {m: (_normalized(h) if h is not None else {}) for m, h in methods.items()}
        w = config.linear_weight_bm25
        for code in codes:
            fused[code] = (w * norm["bm25"].get(code, 0.0)
                           + (1 - w) * norm["embedding"].get(code, 0.0))

    ordered = sorted(codes, key=lambda c: (-fused[c], c))[: config.k]

    def method_fields(method: str, code: str) -> tuple[int | None, float | None, str]:
        if ranks[method] is None:
            return None, None, NOT_RUN
        if code not in ranks[method]:
            return None, None, NOT_APPEARED
        return ranks[method][code], raw[method][code], APPEARED

    out: list[Candidate] = []
    for i, code in enumerate(ordered, start=1):
        b_rank, b_score, b_status = method_fields("bm25", code)
        e_rank, e_score, e_status = method_fields("embedding", code)
        out.append(Candidate(i, code, fused[code], b_rank, b_score, b_status,
                             e_rank, e_score, e_status))
    return out


# --- indeks BM25 di memori, dicocokkan dengan checksum baris `retrieval_indexes` ---------------

_BM25_CACHE: dict[uuid.UUID, tuple[bm25.BM25Index, dict[str, str]]] = {}
_CACHE_LIMIT = 4


def _bm25_for(session: Session, index: RetrievalIndex) -> tuple[bm25.BM25Index, dict[str, str]]:
    cached = _BM25_CACHE.get(index.id)
    if cached is not None:
        return cached
    docs = build_indexes.load_group_documents(session, index.kbli_version_id)
    built = build_indexes.build_bm25(docs)
    if (built.stats_sha256() != index.content_sha256
            or build_indexes.indexed_text_sha256(docs) != index.indexed_text_sha256
            or built.params != index.params):
        raise RetrievalRejected([research_guard.reason("INDEKS_TIDAK_SEPASANG")])
    if len(_BM25_CACHE) >= _CACHE_LIMIT:
        _BM25_CACHE.clear()
    titles = {d.code: d.title for d in docs}
    _BM25_CACHE[index.id] = (built, titles)
    return built, titles


def _check_pairing(
    kbli_version_id: uuid.UUID,
    config: RetrievalConfig,
    bm25_index: RetrievalIndex | None,
    embedding_index: RetrievalIndex | None,
) -> None:
    needed = [(bm25_index, "BM25")]
    if config.retrieval_mode == "HIBRIDA":
        needed.append((embedding_index, "EMBEDDING"))
    for index, kind in needed:
        if (index is None or index.kind != kind or index.kbli_version_id != kbli_version_id
                or index.normalizer_version != text_normalizer.VERSION):
            raise RetrievalRejected([research_guard.reason("INDEKS_TIDAK_SEPASANG")])
    if (config.retrieval_mode == "HIBRIDA"
            and bm25_index.indexed_text_sha256 != embedding_index.indexed_text_sha256):
        raise RetrievalRejected([research_guard.reason("INDEKS_TIDAK_SEPASANG")])


def query_text(masked: masking.MaskedPayload) -> str:
    parts = [masking.strip_marks(masked.payload.get(key)) for key in QUERY_FIELDS]
    return text_normalizer.normalize(" ".join(parts))


def retrieve(
    session: Session,
    masked: masking.MaskedPayload,
    *,
    kbli_version_id: uuid.UUID,
    config: RetrievalConfig,
    vector_backend: VectorBackend,
    bm25_index: RetrievalIndex | None,
    embedding_index: RetrievalIndex | None,
    embedder: embedding.EmbeddingAdapter | None = None,
) -> RetrievalResult:
    start = time.perf_counter()
    _check_pairing(kbli_version_id, config, bm25_index, embedding_index)
    hybrid = config.retrieval_mode == "HIBRIDA"
    emb_index = embedding_index if hybrid else None

    metadata: dict[str, Any] = {
        "retrieval_mode": config.retrieval_mode,
        "k": config.k,
        "fusion": config.fusion_params(),
        "kbli_version_id": str(kbli_version_id),
        "bm25_index_id": str(bm25_index.id),
        "bm25_params": dict(bm25_index.params),
        "embedding_index_id": str(emb_index.id) if emb_index else None,
        "embedding_model": (
            {"name": emb_index.embedding_model_name, "version": emb_index.embedding_model_version,
             "is_simulated": emb_index.is_simulated} if emb_index else None
        ),
        "vector_backend": vector_backend if emb_index else None,
        "normalizer_version": text_normalizer.VERSION,
        "masking_version": masked.version,
        "query_fields": list(QUERY_FIELDS),
        "label": (embedding.SIMULATION_LABEL if emb_index is not None and emb_index.is_simulated
                  else None),
    }

    text = query_text(masked)
    if not text:
        metadata["duration_ms"] = int((time.perf_counter() - start) * 1000)
        return RetrievalResult(STATUS_EMPTY, [], metadata, dict(EMPTY_REASON), text)

    index, titles = _bm25_for(session, bm25_index)
    bm25_hits = index.search(text.split(), limit=config.pool_size)

    emb_hits = None
    if emb_index is not None:
        adapter = embedder or embedding.adapter_for(emb_index.embedding_model_name)
        (vector,) = adapter.embed([text])
        emb_hits = cosine_search(session, emb_index.id, vector, limit=config.pool_size,
                                 backend=vector_backend)

    candidates = [
        Candidate(**{**asdict(c), "title": titles.get(c.code)})
        for c in fuse(bm25_hits, emb_hits, config)
    ]
    metadata["duration_ms"] = int((time.perf_counter() - start) * 1000)
    if not candidates:
        return RetrievalResult(STATUS_EMPTY, [], metadata, dict(NO_MATCH_REASON), text)
    return RetrievalResult(STATUS_OK, candidates, metadata, None, text)
