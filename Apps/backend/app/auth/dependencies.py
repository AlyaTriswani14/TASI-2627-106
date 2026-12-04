"""Dependensi FastAPI untuk sesi dan peran (research R4, R6; contracts/api.md §1).

Urutan pemeriksaan: sesi (401 `UNAUTHENTICATED`) → peran (403 `ACCESS_DENIED`). Operator desa
tanpa penugasan desa ditolak 403 pada semua akses data (data-model.md `users.village_code`).
Alasan penolakan (`reason`) hanya untuk log operasional, tidak dikirim ke klien.
"""

from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.sessions import COOKIE_NAME, user_for_token
from app.db import get_db
from app.models.users import User
from app.schemas.errors import AppError

OPERATOR = "OPERATOR_DESA"
STAFF = "STAF_DINAS"


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise AppError("UNAUTHENTICATED", reason="tanpa_sesi")
    user = user_for_token(db, token)
    if user is None:
        raise AppError("UNAUTHENTICATED", reason="sesi_tidak_sah")
    # Dibaca AccessLogMiddleware dan log penolakan; hanya UUID internal.
    request.state.user_id = str(user.id)
    return user


def require_roles(*roles: str) -> Callable[..., User]:
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise AppError("ACCESS_DENIED", reason="peran")
        if user.role == OPERATOR and user.village_code is None:
            raise AppError("ACCESS_DENIED", reason="operator_tanpa_desa")
        return user

    return dependency
