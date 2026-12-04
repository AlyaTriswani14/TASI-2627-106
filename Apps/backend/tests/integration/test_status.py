"""Ubah status operasional (T050; FR-025, data-model.md transisi status, contracts §3.4)."""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.businesses import Business
from app.models.revisions import BusinessRevision
from tests.conftest import World


def key() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def change(client, business_id, **body):
    return client.post(f"/api/businesses/{business_id}/status", json=body, headers=key())


def field_names(response) -> list[str]:
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    return [f["field"] for f in response.json()["error"]["fields"]]


def revision_count(world: World) -> int:
    world.session.expire_all()
    return world.session.scalar(select(func.count()).select_from(BusinessRevision))


def test_status_without_reason_rejected(world: World, as_user) -> None:
    response = change(
        as_user(world.users.operator_a), world.businesses.a.id,
        operational_status="BERHENTI", revision=1,
    )
    assert field_names(response) == ["reason"]
    assert revision_count(world) == 0


@pytest.mark.parametrize(
    "reason", ["", "usaha sudah tutup", "KOREKSI_ISIAN", "DUPLIKAT_DITINJAU", None]
)
def test_status_reason_must_be_status_code(world: World, as_user, reason) -> None:
    response = change(
        as_user(world.users.operator_a), world.businesses.a.id,
        operational_status="BERHENTI", reason=reason, revision=1,
    )
    assert field_names(response) == ["reason"]


def test_status_same_as_current_rejected(world: World, as_user) -> None:
    response = change(
        as_user(world.users.operator_a), world.businesses.a.id,
        operational_status="AKTIF", reason="KOREKSI_STATUS", revision=1,
    )
    assert field_names(response) == ["operational_status"]
    assert revision_count(world) == 0


def test_status_unknown_value_rejected(world: World, as_user) -> None:
    response = change(
        as_user(world.users.operator_a), world.businesses.a.id,
        operational_status="DIHAPUS", reason="KOREKSI_STATUS", revision=1,
    )
    assert field_names(response) == ["operational_status"]


def test_status_change_with_reason(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    response = change(
        client, world.businesses.a.id,
        operational_status="BERHENTI", reason="PERUBAHAN_KEADAAN_USAHA", revision=1,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["operational_status"] == "BERHENTI" and body["revision"] == 2
    assert body["verified_by"]["id"] == str(world.users.operator_a.id)

    # Record tetap ada dan dapat dibaca; tidak ada status "dihapus".
    detail = client.get(f"/api/businesses/{world.businesses.a.id}").json()
    assert detail["operational_status"] == "BERHENTI"
    world.session.expire_all()
    business = world.session.get(Business, world.businesses.a.id)
    assert business is not None and business.updated_by == world.users.operator_a.id
    revision = world.session.scalar(
        select(BusinessRevision).where(BusinessRevision.business_id == business.id)
    )
    assert revision.revision == 2
    assert revision.business_snapshot["operational_status"] == "BERHENTI"


def test_any_transition_allowed(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    revision = 1
    for status in ("PINDAH", "BERHENTI", "AKTIF", "BERHENTI", "PINDAH", "AKTIF"):
        response = change(
            client, world.businesses.a.id,
            operational_status=status, reason="KOREKSI_STATUS", revision=revision,
        )
        assert response.status_code == 200, (status, response.text)
        revision = response.json()["revision"]
    assert revision == 7


def test_status_with_stale_revision_conflicts(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    ok = change(client, world.businesses.a.id,
                operational_status="PINDAH", reason="KOREKSI_STATUS", revision=1)
    assert ok.status_code == 200
    stale = change(client, world.businesses.a.id,
                   operational_status="BERHENTI", reason="KOREKSI_STATUS", revision=1)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"
    assert client.get(f"/api/businesses/{world.businesses.a.id}").json()[
        "operational_status"
    ] == "PINDAH"


def test_status_without_idempotency_key_rejected(world: World, as_user) -> None:
    response = as_user(world.users.operator_a).post(
        f"/api/businesses/{world.businesses.a.id}/status",
        json={"operational_status": "BERHENTI", "reason": "KOREKSI_STATUS", "revision": 1},
    )
    assert field_names(response) == ["Idempotency-Key"]
