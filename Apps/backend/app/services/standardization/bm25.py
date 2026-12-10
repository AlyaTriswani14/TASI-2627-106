"""BM25 Okapi mandiri (fitur 003 T078; research R7, KT-132).

skor(d, q) = Σ_{t ∈ q unik} IDF(t) · tf·(k1 + 1) / (tf + k1·(1 − b + b·|d|/avgdl)),
IDF(t) = ln(1 + (N − df + 0.5)/(df + 0.5)) (selalu positif).

Token kueri dihitung sekali per istilah unik. Dokumen tanpa istilah kueri tidak dikembalikan. Seri
diputus menurut kode menaik. Indeks dibangun di memori secara deterministik; `stats_sha256` adalah
checksum isi indeks yang dicatat di `retrieval_indexes.content_sha256`.
"""

import hashlib
import json
import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

K1 = 1.2
B = 0.75


@dataclass(frozen=True)
class BM25Index:
    k1: float
    b: float
    codes: tuple[str, ...]
    doc_lengths: tuple[int, ...]
    term_freqs: tuple[dict[str, int], ...]
    doc_freqs: dict[str, int]
    postings: dict[str, tuple[int, ...]]

    @property
    def n_docs(self) -> int:
        return len(self.codes)

    @property
    def avgdl(self) -> float:
        return sum(self.doc_lengths) / self.n_docs if self.n_docs else 0.0

    @property
    def params(self) -> dict[str, float]:
        return {"k1": self.k1, "b": self.b}

    def idf(self, term: str) -> float:
        df = self.doc_freqs.get(term, 0)
        return math.log(1 + (self.n_docs - df + 0.5) / (df + 0.5))

    def scores(self, query_tokens: Iterable[str]) -> dict[str, float]:
        avgdl = self.avgdl or 1.0
        result: dict[int, float] = {}
        for term in sorted(set(query_tokens)):
            docs = self.postings.get(term)
            if not docs:
                continue
            idf = self.idf(term)
            for i in docs:
                tf = self.term_freqs[i][term]
                norm = self.k1 * (1 - self.b + self.b * self.doc_lengths[i] / avgdl)
                result[i] = result.get(i, 0.0) + idf * tf * (self.k1 + 1) / (tf + norm)
        return {self.codes[i]: s for i, s in result.items()}

    def search(self, query_tokens: Iterable[str], limit: int) -> list[tuple[str, float]]:
        ranked = sorted(self.scores(query_tokens).items(), key=lambda item: (-item[1], item[0]))
        return ranked[:limit]

    def stats_sha256(self) -> str:
        stats = {
            "k1": self.k1,
            "b": self.b,
            "n_docs": self.n_docs,
            "doc_lengths": sorted(zip(self.codes, self.doc_lengths, strict=True)),
            "doc_freqs": sorted(self.doc_freqs.items()),
            "term_freqs": sorted(
                (code, sorted(tf.items()))
                for code, tf in zip(self.codes, self.term_freqs, strict=True)
            ),
        }
        canonical = json.dumps(stats, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build(
    documents: Sequence[tuple[str, Sequence[str]]], *, k1: float = K1, b: float = B
) -> BM25Index:
    """`documents` berisi pasangan (kode, token `teks-v1`); urutan masukan tidak berpengaruh."""
    ordered = sorted(documents, key=lambda d: d[0])
    term_freqs = tuple(dict(Counter(tokens)) for _, tokens in ordered)
    doc_freqs: Counter = Counter()
    postings: dict[str, list[int]] = {}
    for i, tf in enumerate(term_freqs):
        for term in tf:
            doc_freqs[term] += 1
            postings.setdefault(term, []).append(i)
    return BM25Index(
        k1=k1,
        b=b,
        codes=tuple(code for code, _ in ordered),
        doc_lengths=tuple(len(tokens) for _, tokens in ordered),
        term_freqs=term_freqs,
        doc_freqs=dict(doc_freqs),
        postings={t: tuple(ix) for t, ix in postings.items()},
    )
