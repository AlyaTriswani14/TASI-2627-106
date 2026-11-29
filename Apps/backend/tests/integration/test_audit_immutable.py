"""audit_events dan business_revisions tidak dapat diubah atau dihapus (T020; FR-029)."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models.audit import AuditEvent
from app.models.revisions import BusinessRevision
from tests.conftest import World


@pytest.fixture
def stored(world: World) -> World:
    business = world.businesses.a
    world.session.add(
        BusinessRevision(
            business_id=business.id,
            revision=1,
            business_snapshot={"data_origin": "ISIAN_FORMULIR"},
            identity_snapshot={},
            created_by=world.users.operator_a.id,
        )
    )
    world.session.add(
        AuditEvent(
            business_id=business.id,
            action="BUSINESS_CREATED",
            actor_kind="PENGGUNA",
            actor_user_id=world.users.operator_a.id,
            revision_before=None,
            revision_after=1,
            changes=[],
            reason="PENDATAAN_BARU",
        )
    )
    world.session.commit()
    return world


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_events SET reason = 'PENDATAAN_BARU'",
        "DELETE FROM audit_events",
        "UPDATE business_revisions SET revision = 1",
        "DELETE FROM business_revisions",
    ],
)
def test_append_only_tables_reject_update_and_delete(stored: World, statement: str) -> None:
    with pytest.raises(DBAPIError) as info:
        stored.session.execute(text(statement))
    assert "append-only" in str(info.value.orig)
    stored.session.rollback()

    assert stored.session.scalar(text("SELECT count(*) FROM audit_events")) == 1
    assert stored.session.scalar(text("SELECT count(*) FROM business_revisions")) == 1
