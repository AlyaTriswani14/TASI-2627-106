"""Model SQLAlchemy fitur 001–003 (specs/00x-*/data-model.md)."""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# Impor semua modul agar metadata lengkap untuk Alembic.
from app.models import (  # noqa: E402, F401
    audit,
    benchmark,
    businesses,
    drafts,
    duplicates,
    idempotency,
    identity,
    imports,
    kbli,
    retrieval,
    revisions,
    rules,
    users,
    wilayah,
)
