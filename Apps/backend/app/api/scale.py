"""GET /api/reference/scale-rule dan /api/scale-preview (contracts 002 §3.4; FR-023–FR-028).

Operator desa dan staf dinas (operator tanpa desa dan pimpinan 403). Pratinjau tidak menyimpan apa
pun; query (modal, kisaran) tidak dicatat di log karena log akses hanya memuat pola rute (R20).
Skala dihitung di server agar hanya ada satu implementasi aturan (R23).
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import OPERATOR, STAFF, require_roles
from app.db import get_db
from app.models.users import User
from app.schemas.errors import error_responses
from app.schemas.scale import ScalePreviewOut, ScaleRuleOut, scale_rule_out
from app.services.quality.rules import load_active_rule
from app.services.quality.scale import scale_result

router = APIRouter()
scale_access = require_roles(OPERATOR, STAFF)


@router.get("/api/reference/scale-rule", responses=error_responses(401, 403))
def scale_rule(
    _user: User = Depends(scale_access), db: Session = Depends(get_db)
) -> ScaleRuleOut:
    return scale_rule_out(load_active_rule(db, "SKALA_USAHA"))


@router.get("/api/scale-preview", responses=error_responses(401, 403, 422))
def scale_preview(
    capital_idr: int | None = Query(None, ge=0),
    annual_sales_band: str | None = Query(None, max_length=20),
    _user: User = Depends(scale_access),
    db: Session = Depends(get_db),
) -> ScalePreviewOut:
    rule = load_active_rule(db, "SKALA_USAHA")
    result = scale_result(capital_idr, annual_sales_band, rule)
    result.pop("computed_at")
    return ScalePreviewOut(**result)
