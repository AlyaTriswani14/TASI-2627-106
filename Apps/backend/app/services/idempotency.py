"""Layanan idempotensi kiriman tanpa menyimpan isi respons (research R8, KT-09; data-model.md).

Hanya permintaan yang berhasil yang dicatat ke `idempotency_keys` dalam transaksi yang sama
dengan penulisan usaha, revisi, dan audit. Permintaan ulang membaca ulang data dari basis data.

Fitur 002 (R19): `execute_idempotent` menerima objek apa pun yang punya `id` (usaha, batch impor,
pasangan duplikat). Kolom `operation` bertipe teks bebas, jadi operasi baru tidak mengubah skema.
"""

import hashlib
import json
import uuid
from collections.abc import Callable
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.idempotency import IdempotencyKey
from app.schemas.errors import AppError

# Operasi fitur 002 (data-model 002 §10; KT-83).
IMPORT_UPLOAD = "IMPORT_UPLOAD"
IMPORT_COMMIT = "IMPORT_COMMIT"
DUPLICATE_MARKING = "DUPLICATE_MARKING"


class HasId(Protocol):
    @property
    def id(self) -> uuid.UUID: ...


def request_hash(
    payload: BaseModel | dict, *, target_id: uuid.UUID | None = None
) -> str:
    """SHA-256 kanonik dari isi permintaan (dan ID target bila ada)."""
    body = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
    canonical: dict[str, object] = {"payload": body}
    if target_id is not None:
        canonical["target_id"] = str(target_id)
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def lookup_key(
    db: Session,
    *,
    user_id: uuid.UUID,
    key: uuid.UUID,
    operation: str,
    digest: str,
) -> IdempotencyKey | None:
    """Cari kunci idempotensi; tolak dengan 422 bila dipakai ulang dengan operasi/isi berbeda."""
    existing = db.get(IdempotencyKey, (user_id, key))
    if existing is None:
        return None
    if existing.operation != operation or existing.request_hash != digest:
        raise AppError("IDEMPOTENCY_KEY_REUSED")
    return existing


def execute_idempotent(
    db: Session,
    *,
    user_id: uuid.UUID,
    key: uuid.UUID,
    operation: str,
    digest: str,
    response_status: int,
    action: Callable[[], HasId],
) -> tuple[uuid.UUID, int]:
    """Jalankan aksi sekali atau kembalikan `(resource_id, response_status)` dari kiriman awal."""
    existing = lookup_key(db, user_id=user_id, key=key, operation=operation, digest=digest)
    if existing is not None:
        return existing.resource_id, existing.response_status

    resource = action()
    db.add(
        IdempotencyKey(
            user_id=user_id,
            key=key,
            operation=operation,
            request_hash=digest,
            resource_id=resource.id,
            response_status=response_status,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = lookup_key(db, user_id=user_id, key=key, operation=operation, digest=digest)
        if winner is not None:
            return winner.resource_id, winner.response_status
        raise
    return resource.id, response_status
