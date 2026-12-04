"""Log operasional satu baris kunci=nilai ke stdout (research R23, KT-25, KT-29).

Yang dicatat hanya metadata: metode, pola rute (bukan URL mentah), status, durasi, dan UUID
internal. Tidak pernah: query string, header, isi permintaan, parameter SQL, kata sandi, token,
atau nilai identitas. Log akses bawaan Uvicorn dimatikan karena memuat URL beserta query.
"""

import logging
import logging.config
import time
import traceback

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app")


class SafeFormatter(logging.Formatter):
    """Traceback hanya berisi jenis galat dan lokasi kode, tanpa pesan galat.

    Pesan galat (mis. ValidationError Pydantic) dapat menyalin nilai masukan; karena itu tidak
    pernah ditulis ke log.
    """

    def formatException(self, ei) -> str:  # noqa: N802 (nama metode bawaan logging)
        exc_type, _exc, tb = ei
        frames = traceback.extract_tb(tb)
        lines = [f"  {f.filename}:{f.lineno} {f.name}" for f in frames]
        name = exc_type.__name__ if exc_type else "Exception"
        return "\n".join([f"galat={name} (pesan tidak dicatat)", *lines])


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "kv": {
            "()": SafeFormatter,
            "format": "ts=%(asctime)s level=%(levelname)s logger=%(name)s %(message)s",
        }
    },
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "kv",
        }
    },
    "loggers": {
        "app": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
        "uvicorn": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
        "uvicorn.error": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
        # Log akses Uvicorn memuat URL + query: dimatikan, diganti AccessLogMiddleware.
        "uvicorn.access": {"handlers": [], "level": "CRITICAL", "propagate": False},
        # Tanpa echo SQL dan parameter.
        "sqlalchemy": {"handlers": ["stdout"], "level": "WARNING", "propagate": False},
        "alembic": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
    },
    "root": {"handlers": ["stdout"], "level": "WARNING"},
}


def configure_logging() -> None:
    logging.config.dictConfig(LOGGING)


def log_event(event: str, **fields: object) -> None:
    """Tulis satu baris kunci=nilai. Pemanggil hanya boleh mengirim metadata/UUID internal."""
    parts = [f"event={event}", *(f"{k}={v}" for k, v in fields.items())]
    logger.info(" ".join(parts))


def route_pattern(scope: Scope) -> str:
    """Pola rute (mis. `/api/businesses/{business_id}`), bukan URL mentah."""
    route = scope.get("route")
    return getattr(route, "path", None) or "<rute tidak dikenal>"


class AccessLogMiddleware:
    """Log akses berisi metode + pola rute + status, tanpa URL mentah atau query."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        status = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            fields: dict[str, object] = {
                "method": scope["method"],
                "route": route_pattern(scope),
                "status": status,
                "ms": round((time.perf_counter() - start) * 1000),
            }
            user_id = scope.get("state", {}).get("user_id")
            if user_id:
                fields["user_id"] = user_id
            log_event("http_request", **fields)
