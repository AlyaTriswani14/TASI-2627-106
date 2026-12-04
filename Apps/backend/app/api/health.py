"""GET /api/health (contracts/api.md §3.1)."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.errors import error_responses

router = APIRouter()


@router.get("/api/health", responses=error_responses(503))
def health(db: Session = Depends(get_db)) -> dict:
    # Kegagalan koneksi → OperationalError → 503 SERVICE_UNAVAILABLE (penangan di app.main).
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
