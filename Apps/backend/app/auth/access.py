"""Satu titik pemeriksaan akses data usaha (research R6, KT-07; Prinsip II).

- Operator desa: hanya usaha di desa penugasannya.
- Staf dinas: semua desa, hanya baca.
- Pimpinan dan operator tanpa desa: ditolak (403).
- Fitur 002 (R18): `require_staff` untuk impor, pasangan duplikat, dan nilai sumber impor; operator
  desa dan pimpinan mendapat 403 tanpa isi. Penolakan dicatat satu baris log oleh penangan
  `AppError` (FR-029a fitur 001).

Record yang tidak ada dan record desa lain menghasilkan respons 404 yang identik. Alasan yang
berbeda (`tidak_ada` / `desa_lain`) hanya dicatat di log operasional (FR-029a).
"""

import uuid

from fastapi import Depends
from sqlalchemy import Select
from sqlalchemy.orm import Session

from app.auth.dependencies import OPERATOR, STAFF, current_user
from app.models.businesses import Business
from app.models.users import User
from app.schemas.errors import AppError


def _ensure_data_role(user: User) -> None:
    if user.role == OPERATOR and user.village_code is None:
        raise AppError("ACCESS_DENIED", reason="operator_tanpa_desa")
    if user.role not in (OPERATOR, STAFF):
        raise AppError("ACCESS_DENIED", reason="peran")


def scope_businesses(stmt: Select, user: User) -> Select:
    """Batasi kueri usaha sesuai peran dan desa pengguna."""
    _ensure_data_role(user)
    if user.role == OPERATOR:
        return stmt.where(Business.village_code == user.village_code)
    return stmt


def load_business(db: Session, user: User, business_id: uuid.UUID, *, write: bool) -> Business:
    """Muat satu usaha bila pengguna berhak; 404 identik untuk tidak ada dan desa lain."""
    _ensure_data_role(user)
    if write and user.role != OPERATOR:
        raise AppError("ACCESS_DENIED", reason="peran")
    business = db.get(Business, business_id)
    if business is None:
        raise AppError.not_found(reason="tidak_ada")
    if user.role == OPERATOR and business.village_code != user.village_code:
        raise AppError.not_found(reason="desa_lain")
    return business


def require_staff(user: User = Depends(current_user)) -> User:
    """Dependensi FastAPI: hanya staf dinas; urutan sesi (401) → peran (403)."""
    if user.role != STAFF:
        reason = "operator_tanpa_desa" if (
            user.role == OPERATOR and user.village_code is None
        ) else "peran"
        raise AppError("ACCESS_DENIED", reason=reason)
    return user
