"""POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me (contracts/api.md §3.2)."""

import uuid

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import current_user
from app.auth.password import hash_password, verify_password
from app.auth.sessions import COOKIE_NAME, create_session, revoke_session
from app.db import get_db
from app.models.users import User
from app.models.wilayah import District, Village
from app.schemas.errors import AppError, StrictModel, error_responses
from app.settings import Settings, get_settings

router = APIRouter(prefix="/api/auth")


class LoginInput(StrictModel):
    username: str = Field(max_length=150)
    password: str = Field(max_length=1024)


class VillageOut(BaseModel):
    code: str
    name: str
    district_code: str
    district_name: str


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    role: str
    village: VillageOut | None


def user_out(db: Session, user: User) -> UserOut:
    village = None
    if user.village_code is not None:
        row = db.execute(
            select(Village.code, Village.name, District.code, District.name)
            .join(District, District.code == Village.district_code)
            .where(Village.code == user.village_code)
        ).one()
        village = VillageOut(
            code=row[0], name=row[1], district_code=row[2], district_name=row[3]
        )
    return UserOut(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        village=village,
    )


_dummy_hash: str | None = None


def _verify_unknown_user(password: str) -> None:
    """Verifikasi tiruan agar waktu respons akun tak dikenal mirip akun yang ada."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("akun-tidak-dikenal")
    verify_password(_dummy_hash, password)


@router.post("/login", responses=error_responses(401, 422, 503))
def login(
    body: LoginInput,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    user = db.scalar(select(User).where(User.username == body.username.strip().lower()))
    if user is None:
        _verify_unknown_user(body.password)
        raise AppError("LOGIN_FAILED", reason="login_gagal")
    # Kata sandi salah dan akun nonaktif tidak dibedakan (contracts/api.md §1).
    if not verify_password(user.password_hash, body.password) or not user.is_active:
        raise AppError("LOGIN_FAILED", reason="login_gagal")
    token = create_session(db, user, settings.SESSION_TTL_HOURS)
    db.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.SESSION_TTL_HOURS * 3600,
        path="/",
        httponly=True,
        samesite="strict",
        secure=settings.COOKIE_SECURE,
    )
    return user_out(db, user)


@router.post("/logout", status_code=204, responses=error_responses(401))
def logout(
    request: Request,
    _user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    revoke_session(db, request.cookies[COOKIE_NAME])
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=settings.COOKIE_SECURE
    )
    return response


@router.get("/me", responses=error_responses(401))
def me(user: User = Depends(current_user), db: Session = Depends(get_db)) -> UserOut:
    return user_out(db, user)
