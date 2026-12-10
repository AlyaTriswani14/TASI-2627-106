"""Fusi peringkat RRF dan linear (fitur 003 T070; research R9, KT-134; FR-019–FR-020).

Contoh tangan: BM25 [a, b, c] dan embedding [c, d, a].
RRF c=60 → a = c = 1/61 + 1/63, b = d = 1/62 → urutan a, c, b, d (seri menurut kode).
"""

import pytest

from app.services.standardization.retrieval import RetrievalConfig, fuse

A, B, C, D = "10001", "10002", "10003", "10004"
BM25_HITS = [(A, 3.0), (B, 2.0), (C, 1.0)]
EMB_HITS = [(C, 0.9), (D, 0.5), (A, 0.1)]


def _codes(cands) -> list[str]:
    return [c.code for c in cands]


def test_defaults() -> None:
    config = RetrievalConfig()
    assert (config.k, config.fusion_method, config.rrf_c, config.pool_size) == (10, "RRF", 60, 100)
    assert config.linear_weight_bm25 == 0.5
    assert config.retrieval_mode == "HIBRIDA"


def test_rrf_hand_example() -> None:
    cands = fuse(BM25_HITS, EMB_HITS, RetrievalConfig(k=5))
    assert _codes(cands) == [A, C, B, D]
    assert cands[0].fused_score == pytest.approx(1 / 61 + 1 / 63)
    assert cands[2].fused_score == pytest.approx(1 / 62)
    assert [c.rank for c in cands] == [1, 2, 3, 4]


def test_absent_candidate_has_null_rank_and_score() -> None:
    cands = {c.code: c for c in fuse(BM25_HITS, EMB_HITS, RetrievalConfig(k=5))}
    assert (cands[B].embedding_rank, cands[B].embedding_score) == (None, None)
    assert cands[B].embedding_status == "TIDAK_MUNCUL"
    assert (cands[D].bm25_rank, cands[D].bm25_score) == (None, None)
    assert cands[D].bm25_status == "TIDAK_MUNCUL"
    assert (cands[A].bm25_rank, cands[A].bm25_score) == (1, 3.0)
    assert (cands[A].embedding_rank, cands[A].embedding_score) == (3, 0.1)
    assert cands[A].bm25_status == cands[A].embedding_status == "MUNCUL"


def test_linear_min_max_default_weight() -> None:
    # bm25 norm: a 1, b 0.5, c 0; emb norm: c 1, d 0.5, a 0 → a .5, c .5, b .25, d .25.
    cands = fuse(BM25_HITS, EMB_HITS, RetrievalConfig(k=5, fusion_method="LINEAR"))
    assert _codes(cands) == [A, C, B, D]
    assert [c.fused_score for c in cands] == pytest.approx([0.5, 0.5, 0.25, 0.25])


def test_linear_weight_changes_order() -> None:
    config = RetrievalConfig(k=5, fusion_method="LINEAR", linear_weight_bm25=0.8)
    cands = fuse(BM25_HITS, EMB_HITS, config)
    assert _codes(cands) == [A, B, C, D]
    assert [c.fused_score for c in cands] == pytest.approx([0.8, 0.4, 0.2, 0.1])


def test_linear_single_value_pool_normalizes_to_one() -> None:
    cands = fuse([(A, 2.5)], [(A, 0.3)], RetrievalConfig(k=5, fusion_method="LINEAR"))
    assert cands[0].fused_score == pytest.approx(1.0)


def test_ties_by_code() -> None:
    cands = fuse([(B, 1.0), (A, 1.0)], [(A, 0.5), (B, 0.5)], RetrievalConfig(k=5))
    assert _codes(cands) == [A, B]


@pytest.mark.parametrize("k", [5, 10, 20])
def test_cut_at_k(k: int) -> None:
    hits = [(f"{20000 + i}", 100.0 - i) for i in range(30)]
    cands = fuse(hits, list(reversed(hits)), RetrievalConfig(k=k))
    assert len(cands) == k
    assert [c.rank for c in cands] == list(range(1, k + 1))


@pytest.mark.parametrize("k", [0, 3, 15, 50])
def test_invalid_k_rejected(k: int) -> None:
    with pytest.raises(ValueError):
        RetrievalConfig(k=k)


def test_invalid_config_rejected() -> None:
    with pytest.raises(ValueError):
        RetrievalConfig(fusion_method="CAMPUR")
    with pytest.raises(ValueError):
        RetrievalConfig(retrieval_mode="EMBEDDING_SAJA")
    with pytest.raises(ValueError):
        RetrievalConfig(k=20, pool_size=10)
    with pytest.raises(ValueError):
        RetrievalConfig(fusion_method="LINEAR", linear_weight_bm25=1.5)
    with pytest.raises(ValueError):
        RetrievalConfig(rrf_c=0)


def test_pool_size_truncates_each_method() -> None:
    bm = [(f"{30000 + i}", 50.0 - i) for i in range(20)]
    emb = [("39999", 0.9), *[(f"{30000 + i}", 0.5 - i / 100) for i in range(20)]]
    cands = fuse(bm, emb, RetrievalConfig(k=5, pool_size=5))
    for c in cands:
        assert c.bm25_rank is None or c.bm25_rank <= 5
        assert c.embedding_rank is None or c.embedding_rank <= 5
    assert all(c.code in {h[0] for h in bm[:5]} | {h[0] for h in emb[:5]} for c in cands)


def test_bm25_only_mode_marks_embedding_not_run() -> None:
    config = RetrievalConfig(k=5, retrieval_mode="BM25_SAJA")
    cands = fuse(BM25_HITS, None, config)
    assert _codes(cands) == [A, B, C]
    for c in cands:
        assert c.embedding_rank is None and c.embedding_score is None
        assert c.embedding_status == "TIDAK_DIJALANKAN"
    assert cands[0].fused_score == pytest.approx(1 / 61)


def test_fusion_params_record() -> None:
    assert RetrievalConfig().fusion_params() == {"method": "RRF", "rrf_c": 60, "pool_size": 100}
    assert RetrievalConfig(fusion_method="LINEAR", linear_weight_bm25=0.7).fusion_params() == {
        "method": "LINEAR", "linear_weight_bm25": 0.7, "pool_size": 100,
    }
