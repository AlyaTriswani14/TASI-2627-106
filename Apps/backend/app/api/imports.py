"""Endpoint impor staf dinas (contracts 002 §3.1; FR-001–FR-011, FR-029; T043).

Setiap rute memakai `require_staff`: urutan sesi (401) → peran (403) diselesaikan sebelum isi
permintaan dibaca atau batch dicari, sehingga operator desa dan pimpinan mendapat 403 identik baik
batch ada maupun tidak. Isi unggahan dibaca bertahap oleh dependensi yang bergantung pada
`require_staff` dan dihentikan begitu melebihi 10 MB (413).

Log hanya memuat UUID batch, hitungan, ukuran, durasi, dan kode alasan (R20); nama berkas, nama
sheet, header, dan nilai sel tidak pernah dicatat.
"""

import time
import urllib.parse
import uuid

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from sqlalchemy.orm import Session

from app.auth.access import require_staff
from app.db import get_db
from app.logging_config import log_event
from app.models.imports import MAX_FILE_BYTES, BatchStatus, RowStatus
from app.models.users import User
from app.schemas.errors import AppError, FieldError, error_responses
from app.schemas.imports import (
    BatchPage,
    CommitInput,
    HeaderInput,
    HeaderOut,
    ImportBatchDetail,
    ImportBatchOut,
    PreviewInput,
    PreviewOut,
    PreviewState,
    RowAction,
    RowActionOut,
    RowPage,
)
from app.services.imports import batches as service
from app.services.imports import commit as commit_service

router = APIRouter(prefix="/api/imports")
IdempotencyKey = Header(alias="Idempotency-Key")
# Konfirmasi menerima isi kosong `{}` atau tanpa isi.
OptionalBody = Body(default=None)
MAX_FILE_NAME = 255
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def upload_body(request: Request, _user: User = Depends(require_staff)) -> bytes:
    """Isi mentah dibaca bertahap; berhenti dengan 413 begitu melebihi 10 MB (R8)."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_FILE_BYTES:
        raise AppError("FILE_TOO_LARGE")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_FILE_BYTES:
            raise AppError("FILE_TOO_LARGE")
        chunks.append(chunk)
    return b"".join(chunks)


def _file_name(raw: str) -> str:
    name = urllib.parse.unquote(raw).replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or len(name) > MAX_FILE_NAME:
        raise AppError("VALIDATION_ERROR", fields=[FieldError(
            field="X-Nama-Berkas", message="Nama berkas wajib diisi, paling banyak 255 karakter."
        )])
    return name


UPLOAD_BODY_DOC = {
    "requestBody": {
        "required": True,
        "content": {"application/octet-stream": {"schema": {"type": "string",
                                                            "format": "binary"}}},
    }
}


@router.post("", status_code=201, responses=error_responses(401, 403, 413, 422, 503),
             openapi_extra=UPLOAD_BODY_DOC)
def upload_import(
    user: User = Depends(require_staff),
    data: bytes = Depends(upload_body),
    file_name: str = Header(alias="X-Nama-Berkas"),
    idempotency_key: uuid.UUID = IdempotencyKey,
    db: Session = Depends(get_db),
) -> ImportBatchOut:
    started = time.perf_counter()
    if not data:
        raise AppError.file_rejected("BUKAN_XLSX")
    batch = service.upload(db, user, data, _file_name(file_name), idempotency_key)
    log_event("import_uploaded", batch_id=batch.id, size=batch.file_size,
              sheets=len(batch.sheets),
              duration_ms=round((time.perf_counter() - started) * 1000))
    return service.batch_out(db, batch)


@router.get("", responses=error_responses(401, 403, 422))
def list_imports(
    status: BatchStatus | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> BatchPage:
    items, total = service.list_batches(db, status=status, page=page, page_size=page_size)
    return BatchPage(items=[service.batch_list_item(db, b) for b in items], page=page,
                     page_size=page_size, total=total)


@router.get("/{batch_id}", responses=error_responses(401, 403, 404, 422))
def get_import(
    batch_id: uuid.UUID,
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ImportBatchDetail:
    return service.batch_detail(db, service.get_batch(db, batch_id))


@router.post("/{batch_id}/header", responses=error_responses(401, 403, 404, 409, 422))
def import_header(
    batch_id: uuid.UUID,
    payload: HeaderInput,
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> HeaderOut:
    batch = service.get_batch(db, batch_id)
    return service.header_info(db, batch, payload.sheet_name, payload.header_row)


@router.put("/{batch_id}/preview", responses=error_responses(401, 403, 404, 409, 422, 503))
def build_preview(
    batch_id: uuid.UUID,
    payload: PreviewInput,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> PreviewOut:
    started = time.perf_counter()
    batch, stale, cancelled = service.build_preview(db, user, batch_id, payload)
    log_event("import_preview", batch_id=batch.id, rows=sum(
        batch.summary.get(k, 0) for k in ("valid", "valid_with_findings", "problem", "excluded")
    ), problem=batch.summary.get("problem", 0), stale=stale, cancelled=cancelled,
        duration_ms=round((time.perf_counter() - started) * 1000))
    return PreviewOut(**service.batch_out(db, batch).model_dump(), stale_corrections=stale,
                      cancelled_corrections=cancelled)


@router.get("/{batch_id}/preview", responses=error_responses(401, 403, 404, 422))
def get_preview(
    batch_id: uuid.UUID,
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> PreviewState:
    batch = service.get_batch(db, batch_id)
    return PreviewState(batch=service.batch_out(db, batch),
                        stale_corrections=service.stale_count(db, batch))


@router.get("/{batch_id}/rows", responses=error_responses(401, 403, 404, 422))
def list_rows(
    batch_id: uuid.UUID,
    status: list[RowStatus] = Query(default=[]),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> RowPage:
    batch = service.get_batch(db, batch_id)
    rows, total = service.rows_page(db, batch, statuses=list(status), page=page,
                                    page_size=page_size)
    return RowPage(items=[service.row_out(r) for r in rows], page=page, page_size=page_size,
                   total=total)


@router.patch("/{batch_id}/rows/{row_number}",
              responses=error_responses(401, 403, 404, 409, 422, 503))
def update_row(
    batch_id: uuid.UUID,
    row_number: int,
    action: RowAction,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> RowActionOut:
    rows, summary = service.apply_row_action(db, user, batch_id, row_number, action)
    return RowActionOut(rows=[service.row_out(r) for r in rows], summary=summary)


@router.post("/{batch_id}/commit", responses=error_responses(401, 403, 404, 409, 422, 503))
def commit_import(
    batch_id: uuid.UUID,
    _payload: CommitInput | None = OptionalBody,
    idempotency_key: uuid.UUID = IdempotencyKey,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ImportBatchOut:
    started = time.perf_counter()
    batch = commit_service.commit_batch(db, user, batch_id, idempotency_key)
    log_event("import_committed", batch_id=batch.id, created=batch.created_count,
              duration_ms=round((time.perf_counter() - started) * 1000))
    return service.batch_out(db, batch)


@router.delete("/{batch_id}", status_code=204, response_class=Response,
               responses=error_responses(401, 403, 404, 409, 422, 503))
def cancel_import(
    batch_id: uuid.UUID,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> Response:
    service.cancel_batch(db, user, batch_id)
    log_event("import_cancelled", batch_id=batch_id)
    return Response(status_code=204)


SOURCE_FILE_DOC = {
    "responses": {"200": {"content": {XLSX_MEDIA_TYPE: {"schema": {"type": "string",
                                                                  "format": "binary"}}},
                          "description": "Berkas asli tanpa perubahan"}}
}


@router.get("/{batch_id}/source-file", response_class=Response,
            responses=error_responses(401, 403, 404, 422), openapi_extra=SOURCE_FILE_DOC)
def download_source_file(
    batch_id: uuid.UUID,
    _user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> Response:
    stored, download_name = service.source_file(db, batch_id)
    log_event("import_source_downloaded", batch_id=batch_id, size=stored.size)
    return Response(
        content=stored.content,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{download_name}"',
            "Cache-Control": "no-store",
            "X-SHA256": stored.sha256,
        },
    )
