"""Kesetaraan peringkat `pgvector` dan `python` (fitur 003 T074; research R1, KT-126).

⏳ Hanya dapat lulus pada Compose `pgvector/pgvector:0.8.1-pg17`. Di Laragon ekstensi `vector` tidak
tersedia sehingga uji ini `skip` dengan alasan.
"""

from collections.abc import Iterator

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import db as app_db
from app.services.standardization import build_indexes, embedding, kbli_ingest, text_normalizer
from app.services.standardization.vector_store import cosine_search
from tests.conftest import truncate_all

QUERIES = (
    "keripik pisang", "kopi bubuk", "tenun ulos", "bengkel motor", "rumah makan", "tahu tempe",
    "budidaya ikan nila", "toko kelontong", "jahit pakaian", "pangkas rambut", "roti kue",
    "kerajinan anyaman", "angkutan penumpang", "warung sembako", "pertanian padi",
    "peternakan ayam", "jasa fotokopi", "penginapan homestay", "las besi", "sablon kaos",
)


@pytest.fixture(scope="module")
def parity(migrated_database: str) -> Iterator[tuple[Session, object]]:
    session = app_db.new_session()
    installed = session.scalar(text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'"))
    if not installed:
        session.close()
        pytest.skip("ekstensi vector tidak tersedia (Laragon)")
    truncate_all()
    try:
        kbli_ingest.ingest_file(session, kbli_ingest.OFFICIAL_FILE)
        built = build_indexes.build_indexes(session)
        session.commit()
        yield session, built.embedding.index_id
    finally:
        session.rollback()
        session.close()
        truncate_all()


@pytest.mark.parametrize("query", QUERIES)
def test_pgvector_ranking_equals_python(parity, query: str) -> None:
    session, index_id = parity
    assert len(QUERIES) == 20
    (vector,) = embedding.SimulatedHashEmbedding().embed([text_normalizer.normalize(query)])
    via_pg = cosine_search(session, index_id, vector, limit=100, backend="pgvector")
    via_py = cosine_search(session, index_id, vector, limit=100, backend="python")
    assert [code for code, _ in via_pg] == [code for code, _ in via_py]
    for (_, a), (_, b) in zip(via_pg, via_py, strict=True):
        assert a == pytest.approx(b, abs=1e-5)
