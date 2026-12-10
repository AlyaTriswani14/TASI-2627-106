"""Pembangunan indeks BM25 dan embedding simulasi (fitur 003 T072; FR-018; R7–R8, KT-132–KT-133).

Kamus yang dipakai adalah kamus resmi yang dilacak Git. Kamus dan indeks dibangun sekali per modul
(fixture modul) lalu tabel dikosongkan di akhir modul.
"""

import hashlib
import json
from collections.abc import Iterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import db as app_db
from app.models.kbli import KbliEntry
from app.models.retrieval import KbliEmbedding, RetrievalIndex
from app.services.standardization import build_indexes, kbli_ingest
from tests.conftest import truncate_all


@pytest.fixture(scope="module")
def built(migrated_database: str) -> Iterator[tuple[Session, object, object]]:
    truncate_all()
    session = app_db.new_session()
    try:
        ingest = kbli_ingest.ingest_file(session, kbli_ingest.OFFICIAL_FILE)
        first = build_indexes.build_indexes(session)
        session.commit()
        yield session, ingest, first
    finally:
        session.rollback()
        session.close()
        truncate_all()


def test_two_indexes_for_active_version(built) -> None:
    session, ingest, first = built
    rows = list(session.scalars(select(RetrievalIndex).order_by(RetrievalIndex.kind)))
    assert [r.kind for r in rows] == ["BM25", "EMBEDDING"]
    assert {r.kbli_version_id for r in rows} == {ingest.version_id}
    assert {r.normalizer_version for r in rows} == {"teks-v1"}
    assert first.bm25.status == first.embedding.status == "DIBUAT"
    assert first.kbli_version_id == ingest.version_id
    assert first.documents == 1559


def test_bm25_index_metadata(built) -> None:
    session, _, first = built
    row = session.get(RetrievalIndex, first.bm25.index_id)
    assert row.kind == "BM25"
    assert row.params == {"k1": 1.2, "b": 0.75}
    assert row.is_simulated is False
    assert row.embedding_model_name is None
    assert len(row.content_sha256) == 64
    assert len(row.indexed_text_sha256) == 64


def test_embedding_index_metadata(built) -> None:
    session, _, first = built
    row = session.get(RetrievalIndex, first.embedding.index_id)
    assert row.kind == "EMBEDDING"
    assert row.params == {"dim": 256}
    assert row.is_simulated is True
    assert row.embedding_model_name == "simulasi-hash-v1"
    assert row.embedding_model_version
    assert len(row.content_sha256) == 64


def test_indexed_text_checksum_is_title_and_description_in_code_order(built) -> None:
    session, ingest, first = built
    entries = session.execute(
        select(KbliEntry.code, KbliEntry.title, KbliEntry.description)
        .where(KbliEntry.version_id == ingest.version_id, KbliEntry.level == "KELOMPOK")
        .order_by(KbliEntry.code)
    ).all()
    assert len(entries) == 1559
    expected = hashlib.sha256(
        json.dumps([[c, t, d] for c, t, d in entries], ensure_ascii=False,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rows = session.scalars(select(RetrievalIndex)).all()
    assert {r.indexed_text_sha256 for r in rows} == {expected}


def test_embeddings_cover_all_groups_256d(built) -> None:
    session, ingest, first = built
    count = session.scalar(
        select(func.count()).select_from(KbliEmbedding)
        .where(KbliEmbedding.index_id == first.embedding.index_id)
    )
    assert count == 1559
    dims = set(session.scalars(
        select(func.array_length(KbliEmbedding.embedding, 1))
        .where(KbliEmbedding.index_id == first.embedding.index_id)
    ))
    assert dims == {256}
    levels = set(session.scalars(
        select(KbliEntry.level).join(KbliEmbedding, KbliEmbedding.entry_id == KbliEntry.id)
    ))
    assert levels == {"KELOMPOK"}


def test_rebuild_is_idempotent(built) -> None:
    session, _, first = built
    again = build_indexes.build_indexes(session)
    session.commit()
    assert again.bm25.status == again.embedding.status == "SUDAH_ADA"
    assert (again.bm25.index_id, again.embedding.index_id) == (
        first.bm25.index_id, first.embedding.index_id,
    )
    assert session.scalar(select(func.count()).select_from(RetrievalIndex)) == 2
    assert session.scalar(select(func.count()).select_from(KbliEmbedding)) == 1559


def test_main_prints_status_twice(built, capsys: pytest.CaptureFixture[str]) -> None:
    build_indexes.main([])
    out = capsys.readouterr().out
    assert "BM25" in out and "sudah ada" in out.lower()
    assert "simulasi" in out.lower()


def test_build_without_dictionary_fails_clearly(migrated_database: str) -> None:
    session = app_db.new_session()
    try:
        with pytest.raises(build_indexes.BuildIndexError):
            build_indexes.build_indexes(session, kbli_version_id=_missing_uuid())
    finally:
        session.rollback()
        session.close()


def _missing_uuid():
    import uuid

    return uuid.UUID("00000000-0000-0000-0000-000000000003")
