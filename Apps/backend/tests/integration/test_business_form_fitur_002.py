"""Penyimpanan formulir mengisi kunci identitas dan asal modal (fitur 002 T024; R10, R15).

Aturan duplikat formulir dan kolom `*_norm` fitur 001 tidak berubah (diuji di `test_duplicates.py`).
"""

import uuid

from sqlalchemy import update

from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from tests.conftest import World
from tests.integration.test_businesses import create, key, update_body


def _stored(world: World, business_id: str) -> tuple[Business, BusinessIdentity]:
    world.session.expire_all()
    business = world.session.get(Business, uuid.UUID(business_id))
    identity = world.session.get(BusinessIdentity, uuid.UUID(business_id))
    assert business is not None and identity is not None
    return business, identity


def test_create_fills_identity_keys_and_capital_origin(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    response = create(client, owner_name="Pengusaha  CONTOH, Formulir",
                      business_type_raw="Anyaman-Pandan")
    assert response.status_code == 201, response.text
    business, identity = _stored(world, response.json()["id"])
    assert identity.owner_name_key == "pengusahacontohformulir"
    assert business.business_type_key == "anyamanpandan"
    assert business.capital_origin == "ISIAN"
    assert business.import_incomplete is False
    # Kolom fitur 001 tetap memakai normalisasi lama (hanya spasi diabaikan).
    assert identity.owner_name_norm == "pengusahacontoh,formulir"


def test_update_sets_capital_origin_and_clears_import_incomplete(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    created = create(client).json()
    business_id = uuid.UUID(created["id"])
    # Simulasikan usaha lama tanpa asal modal dan bertanda belum lengkap.
    world.session.execute(
        update(Business)
        .where(Business.id == business_id)
        .values(capital_origin=None, import_incomplete=True)
    )
    world.session.commit()

    same_capital = client.put(
        f"/api/businesses/{business_id}",
        json=update_body(created, business_type_raw="Tenun Ulos"),
        headers=key(),
    )
    assert same_capital.status_code == 200, same_capital.text
    business, _ = _stored(world, created["id"])
    assert business.import_incomplete is False
    assert business.capital_origin is None  # modal tidak berubah
    assert business.business_type_key == "tenunulos"

    changed = client.put(
        f"/api/businesses/{business_id}",
        json=update_body(same_capital.json(), capital_idr=3_000_000),
        headers=key(),
    )
    assert changed.status_code == 200, changed.text
    business, _ = _stored(world, created["id"])
    assert business.capital_origin == "ISIAN"
