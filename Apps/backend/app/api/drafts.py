"""Endpoint draf formulir server (contracts/api.md §3.5, FR-030)."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy.orm import Session

from app.auth.dependencies import OPERATOR, require_roles
from app.db import get_db
from app.models.users import User
from app.schemas.errors import FieldError, StrictModel, error_responses
from app.services import drafts as service

router = APIRouter(prefix="/api/drafts")

operator_only = require_roles(OPERATOR)
MAX_INT32 = 2_147_483_647


class DraftCreateIn(StrictModel):
    business_id: uuid.UUID | None = None
    base_revision: Annotated[StrictInt, Field(ge=1, le=MAX_INT32)] | None = None
    values: dict[str, Any] = Field(default_factory=dict)


class DraftUpdateIn(StrictModel):
    values: dict[str, Any]
    revision: Annotated[StrictInt, Field(ge=1, le=MAX_INT32)]


class DraftListItem(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID | None
    label: str
    updated_at: datetime
    revision: int


class DraftListOut(BaseModel):
    items: list[DraftListItem]


class DraftCreateOut(BaseModel):
    id: uuid.UUID
    revision: int
    updated_at: datetime
    warnings: list[FieldError]


class DraftDetailOut(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID | None
    base_revision: int | None
    values: dict[str, Any]
    revision: int
    updated_at: datetime
    warnings: list[FieldError]


class DraftUpdateOut(BaseModel):
    revision: int
    updated_at: datetime
    warnings: list[FieldError]


@router.get("", responses=error_responses(401, 403))
def list_drafts(
    user: User = Depends(operator_only),
    db: Session = Depends(get_db),
) -> DraftListOut:
    items = [
        DraftListItem(
            id=d.id,
            business_id=d.business_id,
            label=service.draft_label(d.business_payload or {}),
            updated_at=d.updated_at,
            revision=d.revision,
        )
        for d in service.list_drafts(db, user)
    ]
    return DraftListOut(items=items)


@router.post("", status_code=201, responses=error_responses(401, 403, 404, 422, 503))
def create_draft(
    payload: DraftCreateIn,
    user: User = Depends(operator_only),
    db: Session = Depends(get_db),
) -> DraftCreateOut:
    draft, warnings = service.create_draft(
        db,
        user,
        values=payload.values,
        business_id=payload.business_id,
        base_revision=payload.base_revision,
    )
    return DraftCreateOut(
        id=draft.id,
        revision=draft.revision,
        updated_at=draft.updated_at,
        warnings=warnings,
    )


@router.get("/{draft_id}", responses=error_responses(401, 403, 404, 422))
def get_draft(
    draft_id: uuid.UUID,
    user: User = Depends(operator_only),
    db: Session = Depends(get_db),
) -> DraftDetailOut:
    draft = service.load_owned_draft(db, user, draft_id)
    values = service.merge_payload(draft)
    warnings = service.compute_warnings(db, user, values)
    return DraftDetailOut(
        id=draft.id,
        business_id=draft.business_id,
        base_revision=draft.base_revision,
        values=values,
        revision=draft.revision,
        updated_at=draft.updated_at,
        warnings=warnings,
    )


@router.put("/{draft_id}", responses=error_responses(401, 403, 404, 409, 422, 503))
def update_draft(
    draft_id: uuid.UUID,
    payload: DraftUpdateIn,
    user: User = Depends(operator_only),
    db: Session = Depends(get_db),
) -> DraftUpdateOut:
    draft = service.load_owned_draft(db, user, draft_id)
    updated, warnings = service.update_draft(
        db,
        user,
        draft,
        values=payload.values,
        expected_revision=payload.revision,
    )
    return DraftUpdateOut(
        revision=updated.revision,
        updated_at=updated.updated_at,
        warnings=warnings,
    )


@router.delete("/{draft_id}", status_code=204, responses=error_responses(401, 403, 404, 422))
def delete_draft(
    draft_id: uuid.UUID,
    user: User = Depends(operator_only),
    db: Session = Depends(get_db),
) -> Response:
    service.delete_draft(db, user, draft_id)
    return Response(status_code=204)
