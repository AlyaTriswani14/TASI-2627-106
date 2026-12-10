"""Aplikasi FastAPI: amplop kesalahan, log akses aman, dan router (contracts/api.md)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError

from app.api import (
    auth,
    benchmark,
    businesses,
    drafts,
    duplicate_pairs,
    health,
    imports,
    meta,
    reference,
    reference_kbli,
    scale,
)
from app.db import new_session
from app.logging_config import AccessLogMiddleware, configure_logging, log_event, route_pattern
from app.models.wilayah import ReferenceVersion
from app.schemas.errors import AppError, field_errors
from app.services.standardization.vector_store import detect_vector_backend
from app.services.standardization.worker import BenchmarkWorker, recover_orphaned_runs
from app.settings import STANDARDIZATION_SIMULATED, ensure_mode_allowed, get_settings

configure_logging()
logger = logging.getLogger("app")


async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    if exc.reason:
        # Satu baris per penolakan: hanya UUID pengguna, metode, pola rute, status, alasan
        # (FR-029a, research R6). Tanpa URL mentah, query, isi permintaan, atau ID record.
        fields: dict[str, object] = {}
        user_id = getattr(request.state, "user_id", None)
        if user_id:
            fields["user_id"] = user_id
        log_event(
            "access_denied",
            **fields,
            method=request.method,
            route=route_pattern(request.scope),
            status=exc.status,
            reason=exc.reason,
        )
    return JSONResponse(status_code=exc.status, content=exc.body())


async def _validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    error = AppError("VALIDATION_ERROR", fields=field_errors(exc.errors()))
    return JSONResponse(status_code=error.status, content=error.body())


async def _database_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    log_event("database_unavailable", method=request.method, error=type(exc).__name__)
    error = AppError("SERVICE_UNAVAILABLE")
    return JSONResponse(status_code=error.status, content=error.body())


def active_region_is_example() -> bool | None:
    """`is_example` versi wilayah aktif, atau None bila belum ada."""
    with new_session() as session:
        return session.scalar(
            select(ReferenceVersion.is_example).where(
                ReferenceVersion.kind == "WILAYAH", ReferenceVersion.is_active.is_(True)
            )
        )


def current_vector_backend() -> str | None:
    """`VECTOR_BACKEND` dari `pg_extension` (R1). None bila basis data belum dapat dihubungi."""
    try:
        with new_session() as session:
            return detect_vector_backend(session)
    except SQLAlchemyError as exc:
        log_event("vector_backend_unknown", error=type(exc).__name__)
        return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Mode research gagal start bila wilayah contoh atau standardisasi simulasi (FR-036, R18).
    settings = get_settings()
    mode = settings.APP_MODE
    if mode == "research":
        ensure_mode_allowed(
            mode,
            region_is_example=active_region_is_example(),
            standardization_simulated=STANDARDIZATION_SIMULATED,
        )
    # Fitur 003 (T028): backend vektor ditentukan sekali saat start dan dicatat di hasil retrieval.
    app.state.vector_backend = current_vector_backend()
    # Fitur 003 (T110): pulihkan run yatim, lalu jalankan pekerja antrean bila diaktifkan.
    try:
        recover_orphaned_runs(new_session)
    except SQLAlchemyError as exc:
        log_event("benchmark_recover_skipped", error=type(exc).__name__)
    bg_worker: BenchmarkWorker | None = None
    if settings.BENCHMARK_WORKER_ENABLED:
        bg_worker = BenchmarkWorker(session_factory=new_session)
        bg_worker.start()
    app.state.benchmark_worker = bg_worker
    log_event("app_start", mode=mode, vector_backend=app.state.vector_backend)
    try:
        yield
    finally:
        if bg_worker is not None:
            bg_worker.stop()
            app.state.benchmark_worker = None


def create_app() -> FastAPI:
    app = FastAPI(
        title="Prototipe Pendataan UMKM",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(OperationalError, _database_unavailable_handler)
    app.add_exception_handler(InterfaceError, _database_unavailable_handler)
    app.add_middleware(AccessLogMiddleware)
    app.include_router(health.router)
    app.include_router(meta.router)
    app.include_router(auth.router)
    app.include_router(reference.router)
    app.include_router(reference_kbli.router)
    app.include_router(benchmark.router)
    app.include_router(businesses.router)
    app.include_router(drafts.router)
    app.include_router(imports.router)
    app.include_router(duplicate_pairs.router)
    app.include_router(scale.router)
    return app


app = create_app()
