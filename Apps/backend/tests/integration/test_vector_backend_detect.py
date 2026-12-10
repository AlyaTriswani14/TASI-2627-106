"""Deteksi `VECTOR_BACKEND` dari `pg_extension` (T019; research R1, KT-126).

Hasil mengikuti lingkungan uji saat itu: Laragon tanpa `vector` → `python`; Compose dengan ekstensi
→ `pgvector`. Kedua cabang juga diuji dengan sesi tiruan agar tidak bergantung lingkungan.
"""

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.standardization.vector_store import detect_vector_backend


def _installed(session: Session) -> bool:
    return bool(session.scalar(text(
        "SELECT count(*) FROM pg_extension WHERE extname = 'vector'"
    )))


def test_detect_matches_current_environment(db_session: Session) -> None:
    expected = "pgvector" if _installed(db_session) else "python"
    assert detect_vector_backend(db_session) == expected


class _FakeSession:
    def __init__(self, count: int) -> None:
        self.count = count
        self.sql: list[str] = []

    def scalar(self, statement: object) -> int:
        self.sql.append(str(statement))
        return self.count


def test_detect_pgvector_when_extension_present() -> None:
    fake = _FakeSession(1)
    assert detect_vector_backend(fake) == "pgvector"  # type: ignore[arg-type]
    assert "pg_extension" in fake.sql[0]


def test_detect_python_when_extension_absent() -> None:
    assert detect_vector_backend(_FakeSession(0)) == "python"  # type: ignore[arg-type]


def test_lifespan_stores_backend_in_app_state(client: TestClient, db_session: Session) -> None:
    expected = "pgvector" if _installed(db_session) else "python"
    assert client.app.state.vector_backend == expected
