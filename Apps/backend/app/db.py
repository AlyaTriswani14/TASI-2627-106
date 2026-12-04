"""Engine SQLAlchemy sinkron + psycopg 3 dan sesi per permintaan (research R3, KT-04).

Penulisan melakukan `session.commit()` sekali di akhir layanan, sebelum respons dibentuk, sehingga
respons sukses tidak pernah dikirim untuk transaksi yang gagal. Kegagalan koneksi basis data
diterjemahkan menjadi SERVICE_UNAVAILABLE oleh penangan di `app.main`.
"""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.settings import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def configure_engine(url: str) -> Engine:
    """Membuat (ulang) engine; dipakai saat start dan oleh uji."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    connect_args: dict[str, int] = {}
    if url.startswith("postgresql") and "connect_timeout=" not in url:
        # Fail fast (~3 dtk) saat DB tidak aktif agar UI tidak terasa membeku terlalu lama.
        connect_args["connect_timeout"] = 3
    # hide_parameters: parameter SQL (bisa berisi NIK/nama) tidak masuk pesan galat (FR-038).
    _engine = create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args=connect_args,
    )
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        configure_engine(get_settings().DATABASE_URL)
    assert _engine is not None
    return _engine


def new_session() -> Session:
    get_engine()
    assert _session_factory is not None
    return _session_factory()


def get_db() -> Iterator[Session]:
    """Dependensi FastAPI: satu sesi per permintaan; rollback bila tidak di-commit."""
    session = new_session()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
