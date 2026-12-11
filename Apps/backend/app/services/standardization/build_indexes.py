"""Pembangunan indeks retrieval (fitur 003 T081; FR-018; research R7–R8, KT-132–KT-133).

`uv run python -m app.services.standardization.build_indexes [--version-id UUID]`

Untuk versi kamus KBLI aktif (atau versi yang diminta), atas 1.559 kelompok lima digit:

- BM25: token `teks-v1` dari judul + uraian; parameter `{k1, b}`; `content_sha256` = checksum
  statistik indeks. Indeksnya sendiri dibangun ulang di memori saat retrieval dan dicocokkan dengan
  checksum ini.
- Embedding `simulasi-hash-v1` (256-d, `is_simulated=true`); `content_sha256` = SHA-256 seluruh
  vektor (float32, urut kode); vektor disimpan di `kbli_embeddings`.

`indexed_text_sha256` = SHA-256 JSON `[[kode, judul, uraian], …]` urut kode. Bila baris dengan isi
yang sama sudah ada (unik `kind, kbli_version_id, normalizer_version, content_sha256`), baris itu
dipakai ulang tanpa penulisan (idempoten).
"""

import argparse
import hashlib
import json
import struct
import sys
import uuid
from dataclasses import dataclass

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.logging_config import log_event
from app.models.kbli import KbliEntry
from app.models.retrieval import EMBEDDING_DIM, KbliEmbedding, RetrievalIndex
from app.models.wilayah import ReferenceVersion
from app.services.standardization import bm25, embedding, text_normalizer

STATUS_CREATED = "DIBUAT"
STATUS_EXISTS = "SUDAH_ADA"


class BuildIndexError(Exception):
    """Indeks tidak dapat dibangun (mis. kamus belum dimuat)."""


@dataclass(frozen=True)
class GroupDocument:
    entry_id: uuid.UUID
    code: str
    title: str
    description: str

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.description}"


@dataclass(frozen=True)
class IndexStatus:
    index_id: uuid.UUID
    status: str


@dataclass(frozen=True)
class BuildResult:
    kbli_version_id: uuid.UUID
    documents: int
    bm25: IndexStatus
    embedding: IndexStatus


def active_kbli_version_id(session: Session) -> uuid.UUID | None:
    return session.scalar(
        select(ReferenceVersion.id).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )


def load_group_documents(session: Session, version_id: uuid.UUID) -> list[GroupDocument]:
    rows = session.execute(
        select(KbliEntry.id, KbliEntry.code, KbliEntry.title, KbliEntry.description)
        .where(KbliEntry.version_id == version_id, KbliEntry.level == "KELOMPOK")
        .order_by(KbliEntry.code)
    ).all()
    return [GroupDocument(*row) for row in rows]


def indexed_text_sha256(docs: list[GroupDocument]) -> str:
    canonical = json.dumps(
        [[d.code, d.title, d.description] for d in docs], ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_bm25(docs: list[GroupDocument]) -> bm25.BM25Index:
    return bm25.build([(d.code, text_normalizer.tokenize(d.text)) for d in docs])


def float32(values: list[float]) -> list[float]:
    """Nilai seperti yang disimpan kolom `real` (float32), agar checksum sama dengan isi tabel."""
    return list(struct.unpack(f"<{len(values)}f", struct.pack(f"<{len(values)}f", *values)))


def embeddings_sha256(codes: list[str], vectors: list[list[float]]) -> str:
    digest = hashlib.sha256()
    for code, vector in zip(codes, vectors, strict=True):
        digest.update(code.encode("ascii"))
        digest.update(struct.pack(f"<{len(vector)}f", *vector))
    return digest.hexdigest()


def _existing(session: Session, kind: str, version_id: uuid.UUID, content: str) -> uuid.UUID | None:
    return session.scalar(
        select(RetrievalIndex.id).where(
            RetrievalIndex.kind == kind,
            RetrievalIndex.kbli_version_id == version_id,
            RetrievalIndex.normalizer_version == text_normalizer.VERSION,
            RetrievalIndex.content_sha256 == content,
        )
    )


def build_indexes(session: Session, *, kbli_version_id: uuid.UUID | None = None) -> BuildResult:
    """Bangun (atau pakai ulang) indeks BM25 dan embedding simulasi. Commit oleh pemanggil."""
    version_id = kbli_version_id or active_kbli_version_id(session)
    if version_id is None:
        raise BuildIndexError("Kamus KBLI belum dimuat. Jalankan kbli_ingest atau seed lebih dulu.")
    docs = load_group_documents(session, version_id)
    if not docs:
        raise BuildIndexError("Versi kamus KBLI tidak ditemukan atau tidak memiliki kelompok.")
    text_sha = indexed_text_sha256(docs)

    index = build_bm25(docs)
    bm25_sha = index.stats_sha256()
    bm25_id = _existing(session, "BM25", version_id, bm25_sha)
    bm25_status = STATUS_EXISTS
    if bm25_id is None:
        bm25_id, bm25_status = uuid.uuid4(), STATUS_CREATED
        session.add(RetrievalIndex(
            id=bm25_id, kind="BM25", kbli_version_id=version_id,
            normalizer_version=text_normalizer.VERSION, params=index.params,
            indexed_text_sha256=text_sha, content_sha256=bm25_sha, is_simulated=False,
        ))
        session.flush()

    adapter = embedding.SimulatedHashEmbedding()
    vectors = [float32(v) for v in adapter.embed([d.text for d in docs])]
    emb_sha = embeddings_sha256([d.code for d in docs], vectors)
    emb_id = _existing(session, "EMBEDDING", version_id, emb_sha)
    emb_status = STATUS_EXISTS
    if emb_id is None:
        emb_id, emb_status = uuid.uuid4(), STATUS_CREATED
        session.add(RetrievalIndex(
            id=emb_id, kind="EMBEDDING", kbli_version_id=version_id,
            normalizer_version=text_normalizer.VERSION, params={"dim": EMBEDDING_DIM},
            indexed_text_sha256=text_sha, content_sha256=emb_sha,
            embedding_model_name=adapter.model_name,
            embedding_model_version=adapter.model_version, is_simulated=adapter.is_simulated,
        ))
        session.flush()
        session.execute(
            insert(KbliEmbedding),
            [
                {"index_id": emb_id, "entry_id": d.entry_id, "embedding": v}
                for d, v in zip(docs, vectors, strict=True)
            ],
        )
        session.flush()

    log_event(
        "retrieval_indexes_built", kbli_version_id=version_id, documents=len(docs),
        bm25_status=bm25_status, embedding_status=emb_status,
    )
    return BuildResult(
        kbli_version_id=version_id,
        documents=len(docs),
        bm25=IndexStatus(bm25_id, bm25_status),
        embedding=IndexStatus(emb_id, emb_status),
    )


def describe(result: BuildResult) -> list[str]:
    def state(status: IndexStatus) -> str:
        return "dibuat" if status.status == STATUS_CREATED else "sudah ada, dipakai ulang"

    return [
        f"Indeks BM25 {state(result.bm25)}: {result.bm25.index_id} "
        f"({result.documents} kelompok, {text_normalizer.VERSION}).",
        f"Indeks embedding {embedding.SIMULATED_MODEL_NAME} {state(result.embedding)}: "
        f"{result.embedding.index_id} ({embedding.SIMULATION_LABEL}).",
    ]


def main(argv: list[str] | None = None) -> None:
    from app.db import new_session

    parser = argparse.ArgumentParser(
        description="Membangun indeks BM25 dan embedding simulasi untuk kamus KBLI (idempoten)."
    )
    parser.add_argument("--version-id", type=uuid.UUID, default=None,
                        help="ID versi kamus KBLI (bawaan: versi aktif)")
    args = parser.parse_args(argv)

    session = new_session()
    try:
        result = build_indexes(session, kbli_version_id=args.version_id)
        session.commit()
    except BuildIndexError as exc:
        session.rollback()
        print(f"Gagal: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()
    print(f"Versi kamus KBLI: {result.kbli_version_id}")
    for line in describe(result):
        print(line)


if __name__ == "__main__":
    main()
