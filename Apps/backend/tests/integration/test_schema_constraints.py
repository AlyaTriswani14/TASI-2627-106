"""Basis data sebagai jaring terakhir: CHECK, FK komposit, dan tipe string (T019; FR-011–FR-014)."""

import uuid

import pytest
from sqlalchemy import String, inspect, select
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.users import User
from tests.conftest import DISTRICT_1, DISTRICT_2, VILLAGE_A, World


def _expect_rejected(
    session: Session, obj: object, *, column: InstrumentedAttribute | None = None
) -> None:
    """Flush harus ditolak basis data.

    Tanpa `column` hanya IntegrityError (CHECK/FK/UNIQUE) yang diterima. Dengan `column`,
    DataError juga diterima, tetapi penolakan harus berasal dari kolom itu: CHECK
    `ck_<tabel>_<kolom>_format`, atau batas panjang VARCHAR kolom itu (SQLSTATE 22001).
    """
    session.add(obj)
    with pytest.raises((IntegrityError, DataError)) as excinfo:
        session.flush()
    session.rollback()
    err = excinfo.value
    if column is None:
        assert isinstance(err, IntegrityError), type(err).__name__
        return

    target = column.property.columns[0]
    if isinstance(err, IntegrityError):
        assert err.orig.diag.constraint_name == f"ck_{target.table.name}_{target.key}_format"
        return

    # PostgreSQL tidak menyebut nama kolom pada 22001; buktikan bahwa tipe pada pesan sama
    # dengan tipe kolom dan bahwa hanya kolom itu yang nilainya melebihi panjangnya.
    assert err.orig.sqlstate == "22001"
    assert f"character varying({target.type.length})" in err.orig.diag.message_primary
    too_long = {
        c.key
        for c in inspect(type(obj)).columns
        if isinstance(c.type, String)
        and c.type.length is not None
        and isinstance(getattr(obj, c.key), str)
        and len(getattr(obj, c.key)) > c.type.length
    }
    assert too_long == {target.key}


def _business(world: World, **overrides: object) -> Business:
    values: dict = {
        "district_code": DISTRICT_1,
        "village_code": VILLAGE_A,
        "data_origin": "ISIAN_FORMULIR",
        "created_by": world.users.operator_a.id,
    }
    values.update(overrides)
    return Business(**values)


def test_capital_negative_rejected(world: World) -> None:
    _expect_rejected(world.session, _business(world, capital_idr=-5))


@pytest.mark.parametrize("nib", ["123456789012", "12345678901234", "01234567890ab"])
def test_nib_not_13_digits_rejected(world: World, nib: str) -> None:
    _expect_rejected(world.session, _business(world, nib=nib), column=Business.nib)


def test_has_nib_false_with_nib_rejected(world: World) -> None:
    _expect_rejected(world.session, _business(world, has_nib=False, nib="0123456789012"))


def test_years_operating_negative_rejected(world: World) -> None:
    _expect_rejected(world.session, _business(world, years_operating=-1))


@pytest.mark.parametrize("nik", ["099901010190001", "09990101019000011", "0999O10101900001"])
def test_nik_not_16_digits_rejected(world: World, nik: str) -> None:
    # business_identity sudah ada untuk usaha a (1:1); uji memakai usaha baru.
    business = _business(world)
    world.session.add(business)
    world.session.flush()
    _expect_rejected(
        world.session,
        BusinessIdentity(business_id=business.id, nik=nik),
        column=BusinessIdentity.nik,
    )


def test_phone_with_letters_rejected(world: World) -> None:
    business = _business(world)
    world.session.add(business)
    world.session.flush()
    _expect_rejected(world.session, BusinessIdentity(business_id=business.id, phone="0800abc"))


def test_village_district_mismatch_rejected(world: World) -> None:
    # Desa A berada di kecamatan 1, bukan kecamatan 2 (FK komposit).
    _expect_rejected(world.session, _business(world, district_code=DISTRICT_2))


def test_standardization_status_only_simulasi(world: World) -> None:
    _expect_rejected(world.session, _business(world, standardization_status="TERKODE"))


def test_created_by_null_only_for_seed_origin(world: World) -> None:
    _expect_rejected(world.session, _business(world, created_by=None))


def test_village_code_on_non_operator_rejected(world: World) -> None:
    _expect_rejected(
        world.session,
        User(
            username="uji.staf.berdesa",
            display_name="Staf Berdesa",
            password_hash="x",
            role="STAF_DINAS",
            village_code=VILLAGE_A,
        ),
    )


def test_leading_zeros_preserved(world: World) -> None:
    business = _business(world, nib="0123456789012", has_nib=True)
    world.session.add(business)
    world.session.flush()
    world.session.add(
        BusinessIdentity(business_id=business.id, nik="0999010101900099", phone="080000000099")
    )
    world.session.commit()
    world.session.expire_all()

    stored = world.session.get(Business, business.id)
    identity = world.session.get(BusinessIdentity, business.id)
    assert stored is not None and identity is not None
    assert stored.nib == "0123456789012"
    assert identity.nik == "0999010101900099"
    assert identity.phone == "080000000099"


def _audit(world: World, action: str, reason: str | None) -> AuditEvent:
    return AuditEvent(
        business_id=world.businesses.a.id,
        action=action,
        actor_kind="PENGGUNA",
        actor_user_id=world.users.operator_a.id,
        revision_before=None if action == "BUSINESS_CREATED" else 1,
        revision_after=1 if action == "BUSINESS_CREATED" else 2,
        changes=[],
        reason=reason,
    )


@pytest.mark.parametrize(
    "action", ["BUSINESS_CREATED", "STATUS_CHANGED", "DUPLICATE_CONTINUED"]
)
def test_audit_reason_null_rejected_except_update(world: World, action: str) -> None:
    _expect_rejected(world.session, _audit(world, action, None))


def test_audit_reason_null_allowed_for_update(world: World) -> None:
    world.session.add(_audit(world, "BUSINESS_UPDATED", None))
    world.session.commit()
    rows = world.session.scalars(select(AuditEvent)).all()
    assert len(rows) == 1 and rows[0].reason is None


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("BUSINESS_CREATED", "KOREKSI_STATUS"),
        ("BUSINESS_UPDATED", "PENDATAAN_BARU"),
        ("BUSINESS_UPDATED", ""),
        ("STATUS_CHANGED", "KOREKSI_ISIAN"),
        ("STATUS_CHANGED", "alasan teks bebas"),
        ("DUPLICATE_CONTINUED", "DATA_AWAL_SINTETIS"),
    ],
)
def test_audit_reason_must_match_action(world: World, action: str, reason: str) -> None:
    _expect_rejected(world.session, _audit(world, action, reason))


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("BUSINESS_CREATED", "PENDATAAN_BARU"),
        ("BUSINESS_UPDATED", "KOREKSI_ISIAN"),
        ("STATUS_CHANGED", "PERUBAHAN_KEADAAN_USAHA"),
        ("DUPLICATE_CONTINUED", "DUPLIKAT_DITINJAU"),
    ],
)
def test_audit_valid_reason_accepted(world: World, action: str, reason: str) -> None:
    world.session.add(_audit(world, action, reason))
    world.session.commit()


def test_audit_system_actor_requires_null_user_and_created(world: World) -> None:
    event = _audit(world, "BUSINESS_CREATED", "DATA_AWAL_SINTETIS")
    event.actor_kind = "SISTEM_DATA_AWAL"  # actor_user_id masih terisi → ditolak
    _expect_rejected(world.session, event)

    updated = _audit(world, "BUSINESS_UPDATED", None)
    updated.actor_kind = "SISTEM_DATA_AWAL"
    updated.actor_user_id = None
    _expect_rejected(world.session, updated)


def test_unknown_business_fk_rejected(world: World) -> None:
    _expect_rejected(world.session, BusinessIdentity(business_id=uuid.uuid4(), nik=None))
