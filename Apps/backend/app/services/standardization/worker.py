"""Pekerja latar antrean run benchmark dalam proses Uvicorn (fitur 003 T110; R15, KT-140).

Satu thread daemon memproses run `ANTRE` berurutan satu per satu memakai `runner.process_next_run`.
Saat startup, run `BERJALAN` yatim ditandai `GAGAL` ("terhenti karena server berhenti") dan tidak
pernah dilanjutkan diam-diam (FR-043).
"""

import threading
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.logging_config import log_event
from app.models.benchmark import BenchmarkRun
from app.services.standardization import runner


def recover_orphaned_runs(session_factory: Callable[[], Session]) -> int:
    """Tandai run `BERJALAN` yatim menjadi `GAGAL` saat startup."""
    session = session_factory()
    try:
        orphans = session.scalars(
            select(BenchmarkRun).where(BenchmarkRun.status == "BERJALAN")
        ).all()
        if not orphans:
            return 0
        now = datetime.now(UTC)
        for run in orphans:
            run.status = "GAGAL"
            run.error_summary = "Run terhenti karena server berhenti sebelum selesai."
            run.finished_at = now
        session.commit()
        log_event("benchmark_orphans_recovered", count=len(orphans))
        return len(orphans)
    finally:
        session.close()


class BenchmarkWorker:
    """Satu thread pekerja antrean benchmark."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        poll_interval: float = 0.5,
    ) -> None:
        self._session_factory = session_factory
        self._poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="benchmark-worker", daemon=True)
        self._thread.start()

    def notify(self) -> None:
        self._wake_event.set()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            processed = runner.process_next_run(self._session_factory)
            if processed is not None:
                continue
            self._wake_event.wait(timeout=self._poll_interval)
            self._wake_event.clear()
