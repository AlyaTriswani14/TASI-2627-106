"""Fixture uji: basis data `umkm_test`, migrasi sekali per sesi, tabel dikosongkan per uji.

Data uji dibuat langsung lewat ORM dan sepenuhnya sintetis (Prinsip I). Seed demo
(`seed_001.json`) tidak dipakai di sini kecuali oleh uji seed.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import db as app_db
from app.logging_config import LOGGING, SafeFormatter, configure_logging
from app.models import Base
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.users import User
from app.models.wilayah import District, ReferenceVersion, Village
from app.settings import get_settings

# Pekerja latar dimatikan selama uji normal (T110) lewat singleton `get_settings()` tanpa mengubah
# `os.environ`, agar uji nilai bawaan `Settings()` di `test_settings_mode.py` tetap utuh.
get_settings().BENCHMARK_WORKER_ENABLED = False


@pytest.fixture(autouse=True)
def _disable_benchmark_worker_by_default() -> Iterator[None]:
    get_settings().BENCHMARK_WORKER_ENABLED = False
    yield
    get_settings.cache_clear()
    get_settings().BENCHMARK_WORKER_ENABLED = False

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_PASSWORD = "kata-sandi-uji-sintetis"

VILLAGE_A = "99.99.01.2001"
VILLAGE_A2 = "99.99.01.2002"
VILLAGE_B = "99.99.02.2001"
DISTRICT_1 = "99.99.01"
DISTRICT_2 = "99.99.02"


def _test_database_url() -> str:
    settings = get_settings()
    url = settings.TEST_DATABASE_URL
    if not url:
        pytest.exit("TEST_DATABASE_URL belum diisi di Apps/.env.", returncode=2)
    # Pengaman: uji mengosongkan tabel, jadi jangan pernah memakai basis data aplikasi.
    if url == settings.DATABASE_URL or not (make_url(url).database or "").endswith("_test"):
        pytest.exit("TEST_DATABASE_URL harus menunjuk basis data berakhiran _test.", returncode=2)
    return url


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["database_url"] = url
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    return _test_database_url()


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> Iterator[str]:
    """Skema dibangun ulang sekali per sesi (downgrade base → upgrade head)."""
    config = alembic_config(database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    # `fileConfig` di migrations/env.py mematikan logger yang sudah ada (termasuk `app`);
    # pulihkan konfigurasi log produksi agar uji log membaca keluaran yang sebenarnya.
    configure_logging()
    app_db.configure_engine(database_url)
    yield database_url
    app_db.get_engine().dispose()


# Data awal aturan berversi dari migrasi 0006; tidak dikosongkan (fitur 002 T025).
KEEP_TABLES = frozenset({"rule_versions"})


def truncate_all() -> None:
    # TRUNCATE tidak memicu trigger baris append-only; hanya dipakai untuk mengosongkan uji.
    # Tabel impor (import_batches, import_source_files, import_rows) dan
    # duplicate_staff_markings ikut dikosongkan; rule_versions tidak.
    names = ", ".join(
        t.name for t in Base.metadata.sorted_tables if t.name not in KEEP_TABLES
    )
    with app_db.get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def clean_db(migrated_database: str) -> Iterator[str]:
    """Uji yang memakai basis data; tabel dikosongkan sesudahnya."""
    yield migrated_database
    truncate_all()


@pytest.fixture
def db_session(clean_db: str) -> Iterator[Session]:
    session = app_db.new_session()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(clean_db: str) -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def as_user(clean_db: str) -> Iterator:
    """Pabrik `TestClient` per aktor; setiap klien punya cookie sendiri. `None` = tanpa sesi."""
    from app.main import app

    clients: list[TestClient] = []

    def _make(user: User | None) -> TestClient:
        test_client = TestClient(app)
        clients.append(test_client)
        if user is not None:
            response = test_client.post(
                "/api/auth/login", json={"username": user.username, "password": TEST_PASSWORD}
            )
            assert response.status_code == 200, response.text
        return test_client

    yield _make
    for test_client in clients:
        test_client.close()


class AppLogCapture(logging.Handler):
    """Penangkap logger `app` dengan formatter produksi.

    `caplog` tidak dipakai langsung: logger `app` tidak meneruskan ke root (propagate=False) dan
    handler caplog diganti pytest pada setiap fase uji.
    """

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []
        self.setFormatter(SafeFormatter(LOGGING["formatters"]["kv"]["format"]))

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)

    def clear(self) -> None:
        self.records.clear()

    @property
    def text(self) -> str:
        return "\n".join(self.format(record) for record in self.records)


@pytest.fixture
def app_caplog() -> Iterator[AppLogCapture]:
    capture = AppLogCapture()
    logger = logging.getLogger("app")
    logger.addHandler(capture)
    try:
        yield capture
    finally:
        logger.removeHandler(capture)


def access_denied_lines(capture: AppLogCapture) -> list[str]:
    return [r.getMessage() for r in capture.records if "event=access_denied" in r.getMessage()]


@dataclass
class World:
    """Wilayah contoh, akun per peran, dan usaha di desa A/B untuk uji."""

    session: Session
    users: SimpleNamespace = field(default_factory=SimpleNamespace)
    businesses: SimpleNamespace = field(default_factory=SimpleNamespace)

    def add_user(self, username: str, role: str, village_code: str | None) -> User:
        from app.auth.password import hash_password

        user = User(
            username=username,
            display_name=f"Akun Uji {username}",
            password_hash=hash_password(TEST_PASSWORD),
            role=role,
            village_code=village_code,
        )
        self.session.add(user)
        self.session.flush()
        return user

    def add_business(
        self,
        village_code: str,
        district_code: str,
        created_by: User,
        *,
        business_name: str = "Usaha Uji",
        owner_name: str = "Pengusaha Uji",
        nik: str | None = None,
    ) -> Business:
        business = Business(
            district_code=district_code,
            village_code=village_code,
            business_name=business_name,
            business_type_raw="jenis usaha uji",
            capital_idr=1_000_000,
            data_origin="ISIAN_FORMULIR",
            created_by=created_by.id,
        )
        self.session.add(business)
        self.session.flush()
        self.session.add(
            BusinessIdentity(business_id=business.id, owner_name=owner_name, nik=nik)
        )
        self.session.flush()
        return business


def build_regions(session: Session) -> None:
    version = ReferenceVersion(
        kind="WILAYAH",
        version_label="uji-contoh",
        source="Referensi wilayah sintetis (uji)",
        is_example=True,
        is_active=True,
    )
    session.add(version)
    session.flush()
    session.add_all(
        [
            District(code=DISTRICT_1, name="Kecamatan Uji Satu", reference_version_id=version.id),
            District(code=DISTRICT_2, name="Kecamatan Uji Dua", reference_version_id=version.id),
        ]
    )
    session.flush()
    session.add_all(
        [
            Village(code=VILLAGE_A, district_code=DISTRICT_1, name="Desa Uji A",
                    reference_version_id=version.id),
            Village(code=VILLAGE_A2, district_code=DISTRICT_1, name="Desa Uji A2",
                    reference_version_id=version.id),
            Village(code=VILLAGE_B, district_code=DISTRICT_2, name="Desa Uji B",
                    reference_version_id=version.id),
        ]
    )
    session.flush()


@pytest.fixture
def regions(db_session: Session) -> Session:
    build_regions(db_session)
    db_session.commit()
    return db_session


@pytest.fixture
def world(db_session: Session) -> World:
    build_regions(db_session)
    w = World(session=db_session)
    w.users.operator_a = w.add_user("uji.operator.a", "OPERATOR_DESA", VILLAGE_A)
    w.users.operator_a2 = w.add_user("uji.operator.a.kedua", "OPERATOR_DESA", VILLAGE_A)
    w.users.operator_b = w.add_user("uji.operator.b", "OPERATOR_DESA", VILLAGE_B)
    w.users.operator_tanpa_desa = w.add_user("uji.operator.tanpa.desa", "OPERATOR_DESA", None)
    w.users.staf = w.add_user("uji.staf", "STAF_DINAS", None)
    w.users.pimpinan = w.add_user("uji.pimpinan", "PIMPINAN", None)
    w.businesses.a = w.add_business(
        VILLAGE_A, DISTRICT_1, w.users.operator_a, nik="0999010101900001"
    )
    w.businesses.b = w.add_business(
        VILLAGE_B, DISTRICT_2, w.users.operator_b, nik="0999020101900001"
    )
    db_session.commit()
    return w


@pytest.fixture
def import_world(world: World) -> World:
    """`world` dengan nama wilayah fixture impor sintetis (fitur 002; `xlsx_builder`)."""
    from tests.fixtures import xlsx_builder as builder

    names = {
        DISTRICT_1: builder.KEC_1,
        DISTRICT_2: builder.KEC_2,
        VILLAGE_A: builder.DESA_A,
        VILLAGE_A2: builder.DESA_A2,
        VILLAGE_B: builder.DESA_B,
    }
    for code, name in names.items():
        model = District if code.count(".") == 2 else Village
        world.session.get(model, code).name = name
    world.session.commit()
    return world


def upload_import(client: TestClient, data: bytes, *, key: str | None = None,
                  file_name: str = "impor_002_campuran.xlsx"):
    """Unggah isi mentah .xlsx (contracts 002 §3.1). `key=""` = tanpa `Idempotency-Key`."""
    import urllib.parse
    import uuid as _uuid

    headers = {"Content-Type": "application/octet-stream",
               "X-Nama-Berkas": urllib.parse.quote(file_name)}
    if key != "":
        headers["Idempotency-Key"] = key or str(_uuid.uuid4())
    return client.post("/api/imports", content=data, headers=headers)
