"""GET /api/meta: mode, status standardisasi, versi wilayah, akun demo (contracts/api.md §3.1).

Akun demo (nama akun, peran, desa) hanya pada mode demo dan tidak pernah memuat kata sandi
(FR-036, KT-20).
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.users import User
from app.models.wilayah import ReferenceVersion, Village
from app.schemas.errors import error_responses
from app.settings import STANDARDIZATION, Settings, get_settings

router = APIRouter()


@router.get("/api/meta", responses=error_responses(503))
def meta(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    region = db.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "WILAYAH", ReferenceVersion.is_active.is_(True)
        )
    )
    body: dict = {
        "mode": settings.APP_MODE,
        "standardization": STANDARDIZATION,
        "region_reference": (
            {"version_label": region.version_label, "is_example": region.is_example}
            if region
            else None
        ),
    }
    if settings.APP_MODE == "demo":
        rows = db.execute(
            select(User.username, User.role, Village.name)
            .outerjoin(Village, Village.code == User.village_code)
            .where(User.is_active.is_(True))
            .order_by(User.username)
        ).all()
        body["demo_accounts"] = [
            {"username": username, "role": role, "village_name": village_name}
            for username, role, village_name in rows
        ]
    return body
