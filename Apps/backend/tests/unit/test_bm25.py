"""BM25 Okapi mandiri (fitur 003 T068; research R7, KT-132).

Nilai harapan dihitung tangan dengan `k1=1.2`, `b=0.75`, IDF `ln(1 + (N − df + 0.5)/(df + 0.5))`.
Korpus mini: A "kopi bubuk" (dl 2), B "kopi" (dl 1), C "teh celup kemasan" (dl 3); avgdl = 2.
"""

import pytest

from app.services.standardization import bm25

CORPUS = [
    ("10001", ["kopi", "bubuk"]),
    ("10002", ["kopi"]),
    ("10003", ["teh", "celup", "kemasan"]),
]


@pytest.fixture
def index() -> bm25.BM25Index:
    return bm25.build(CORPUS)


def test_default_parameters(index: bm25.BM25Index) -> None:
    assert (bm25.K1, bm25.B) == (1.2, 0.75)
    assert index.params == {"k1": 1.2, "b": 0.75}
    assert index.n_docs == 3
    assert index.avgdl == pytest.approx(2.0)


def test_idf_formula(index: bm25.BM25Index) -> None:
    # df(kopi)=2 → ln(1 + 1.5/2.5) = ln 1.6; df(teh)=1 → ln(1 + 2.5/1.5) = ln(8/3).
    assert index.idf("kopi") == pytest.approx(0.470004, abs=1e-6)
    assert index.idf("teh") == pytest.approx(0.980829, abs=1e-6)


def test_hand_computed_scores_single_term(index: bm25.BM25Index) -> None:
    # A: tf 1, dl 2 → 2.2 / (1 + 1.2·(0.25 + 0.75·1)) = 1 → 0.470004
    # B: tf 1, dl 1 → 2.2 / (1 + 1.2·(0.25 + 0.375)) = 1.257143 → 0.590862
    hits = index.search(["kopi"], limit=10)
    assert [code for code, _ in hits] == ["10002", "10001"]
    assert hits[0][1] == pytest.approx(0.590862, abs=1e-6)
    assert hits[1][1] == pytest.approx(0.470004, abs=1e-6)


def test_hand_computed_scores_two_terms(index: bm25.BM25Index) -> None:
    # C: teh tf 1, dl 3 → 2.2 / (1 + 1.2·(0.25 + 1.125)) = 0.830189 → 0.814273
    hits = index.search(["kopi", "teh"], limit=10)
    assert [code for code, _ in hits] == ["10003", "10002", "10001"]
    assert hits[0][1] == pytest.approx(0.814273, abs=1e-6)


def test_documents_without_query_terms_are_not_returned(index: bm25.BM25Index) -> None:
    assert index.search(["gula"], limit=10) == []
    assert index.search([], limit=10) == []


def test_repeated_query_terms_count_once(index: bm25.BM25Index) -> None:
    assert index.search(["kopi", "kopi"], limit=10) == index.search(["kopi"], limit=10)


def test_limit_truncates(index: bm25.BM25Index) -> None:
    assert [c for c, _ in index.search(["kopi", "teh"], limit=2)] == ["10003", "10002"]


def test_ties_broken_by_code_ascending() -> None:
    tied = bm25.build([("20002", ["roti"]), ("20001", ["roti"]), ("20003", ["kue"])])
    assert [c for c, _ in tied.search(["roti"], limit=10)] == ["20001", "20002"]


def test_stats_checksum_deterministic_and_sensitive() -> None:
    first = bm25.build(CORPUS).stats_sha256()
    again = bm25.build(list(reversed(CORPUS))).stats_sha256()
    assert first == again
    assert len(first) == 64
    changed = bm25.build([*CORPUS[:2], ("10003", ["teh", "celup"])]).stats_sha256()
    assert changed != first
    other_params = bm25.build(CORPUS, k1=1.5).stats_sha256()
    assert other_params != first
