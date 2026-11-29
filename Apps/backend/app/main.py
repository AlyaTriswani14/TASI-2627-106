"""Aplikasi FastAPI: amplop kesalahan, log akses aman, dan router (contracts/api.md)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import InterfaceError, OperationalError

from app.api import auth, businesses, health, meta, reference
from app.db import new_session
from app.logging_config import AccessLogMiddleware, configure_logging, log_event, route_pattern
from app.models.wilayah import ReferenceVersion
from app.schemas.errors import AppError, FieldError
from app.settings import STANDARDIZATION_SIMULATED, ensure_mode_allowed, get_settings

configure_logging()
logger = logging.getLogger("app")

# Pesan per jenis galat Pydantic. Pesan tidak pernah menyalin nilai isian.
_VALIDATION_MESSAGES = {
    "missing": "Isian ini wajib diisi.",
    "extra_forbidden": "Isian ini tidak dikenal.",
    "int_type": "Harus bilangan bulat.",
    "int_parsing": "Harus bilangan bulat.",
    "int_from_float": "Harus bilangan bulat.",
    "bool_type": "Harus ya atau tidak.",
    "bool_parsing": "Harus ya atau tidak.",
    "string_type": "Harus berupa teks.",
    "string_pattern_mismatch": "Format tidak sesuai.",
    "string_too_long": "Teks melebihi batas panjang.",
    "greater_than_equal": "Tidak boleh bernilai negatif.",
    "list_type": "Harus berupa daftar pilihan.",
    "uuid_parsing": "Format pengenal tidak sesuai.",
    "uuid_type": "Format pengenal tidak sesuai.",
    "json_invalid": "Isi permintaan bukan JSON yang sah.",
    "literal_error": "Pilihan tidak dikenal.",
    "enum": "Pilihan tidak dikenal.",
}
_LOC_PREFIXES = {"body", "query", "path", "header", "cookie"}


def _field_errors(exc: RequestValidationError) -> list[FieldError]:
    result: list[FieldError] = []
    seen: set[str] = set()
    for err in exc.errors():
        loc = [str(part) for part in err.get("loc", ())]
        if loc and loc[0] in _LOC_PREFIXES:
            loc = loc[1:]
        field = ".".join(loc) or "body"
        if field in seen:
            continue
        seen.add(field)
        message = _VALIDATION_MESSAGES.get(err.get("type", ""), "Isian tidak valid.")
        result.append(FieldError(field=field, message=message))
    return result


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
    error = AppError("VALIDATION_ERROR", fields=_field_errors(exc))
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


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Mode research gagal start bila wilayah contoh atau standardisasi simulasi (FR-036, R18).
    mode = get_settings().APP_MODE
    if mode == "research":
        ensure_mode_allowed(
            mode,
            region_is_example=active_region_is_example(),
            standardization_simulated=STANDARDIZATION_SIMULATED,
        )
    log_event("app_start", mode=mode)
    yield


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
    app.include_router(businesses.router)
    return app


app = create_app()
