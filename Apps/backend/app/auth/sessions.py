"""Sesi server: token buram di cookie, hash SHA-256 di `user_sessions` (research R4, KT-05).

Token mentah hanya ada di cookie `HttpOnly`; basis data menyimpan hash-nya sehingga kebocoran isi
tabel tidak memberi sesi yang dapat dipakai. Logout mencabut sesi di server (`revoked_at`).
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.users import User, UserSession

COOKIE_NAME = "umkm_session"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User, ttl_hours: int) -> str:
    """Membuat sesi dan mengembalikan token mentah (hanya untuk cookie)."""
    token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(UTC) + timedelta(hours=ttl_hours),
        )
    )
    return token


def user_for_token(db: Session, token: str) -> User | None:
    """Pengguna pemilik sesi sah: belum dicabut, belum kedaluwarsa, akun aktif."""
    return db.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == hash_token(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > func.now(),
            User.is_active.is_(True),
        )
    )


def revoke_session(db: Session, token: str) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.token_hash == hash_token(token), UserSession.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )
