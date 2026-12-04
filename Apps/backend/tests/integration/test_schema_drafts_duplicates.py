"""Skema duplicate_reviews, form_drafts, idempotency_keys (T016; data-model.md, KT-36).

Hanya aturan basis data. Perilaku layanan diuji pada fitur berikutnya: duplikat (T073),
idempotensi (T066), dan draf (T082).
"""

import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app.models.drafts import FormDraft
from app.models.duplicates import DuplicateReview
from app.models.idempotency import IdempotencyKey
from tests.conftest import DISTRICT_1, VILLAGE_A, World


def _rejected_by(session: Session, obj: object, constraint: str) -> None:
    """Flush ditolak oleh constraint bernama itu (bukan galat lain)."""
    session.add(obj)
    with pytest.raises(IntegrityError) as excinfo:
        session.flush()
    session.rollback()
    assert excinfo.value.orig.diag.constraint_name == constraint


def _review(world: World, candidate: uuid.UUID, **overrides: object) -> DuplicateReview:
    values: dict = {
        "business_id": world.businesses.a.id,
        "candidate_business_id": candidate,
        "match_reasons": ["NIK_SAMA"],
        "decision": "LANJUT",
        "explanation": "Usaha berbeda milik pengusaha yang sama.",
        "decided_by": world.users.operator_a.id,
        "business_revision": 1,
    }
    values.update(overrides)
    return DuplicateReview(**values)


@pytest.fixture
def candidate(world: World) -> uuid.UUID:
    business = world.add_business(
        VILLAGE_A, DISTRICT_1, world.users.operator_a, nik="0999010101900001"
    )
    world.session.commit()
    return business.id


# --- duplicate_reviews ---


def test_valid_review_accepted_with_defaults(world: World, candidate: uuid.UUID) -> None:
    review = _review(world, candidate, match_reasons=["NIK_SAMA", "NAMA_SAMA"])
    world.session.add(review)
    world.session.commit()
    world.session.refresh(review)
    assert review.decided_at is not None
    assert review.match_reasons == ["NIK_SAMA", "NAMA_SAMA"]


@pytest.mark.parametrize("reasons", [[], ["NIK_MIRIP"], ["NIK_SAMA", "ALAMAT_SAMA"]])
def test_match_reasons_must_be_known_and_nonempty(
    world: World, candidate: uuid.UUID, reasons: list[str]
) -> None:
    _rejected_by(
        world.session,
        _review(world, candidate, match_reasons=reasons),
        "ck_duplicate_reviews_match_reasons_known",
    )


@pytest.mark.parametrize("decision", ["BATAL", "lanjut", ""])
def test_decision_only_lanjut(world: World, candidate: uuid.UUID, decision: str) -> None:
    _rejected_by(
        world.session,
        _review(world, candidate, decision=decision),
        "ck_duplicate_reviews_decision_lanjut",
    )


@pytest.mark.parametrize("explanation", ["", "   ", "\t "])
def test_explanation_required(world: World, candidate: uuid.UUID, explanation: str) -> None:
    _rejected_by(
        world.session,
        _review(world, candidate, explanation=explanation),
        "ck_duplicate_reviews_explanation_required",
    )


def test_explanation_max_500_chars(world: World, candidate: uuid.UUID) -> None:
    world.session.add(_review(world, candidate, explanation="x" * 500))
    world.session.commit()

    other = world.add_business(VILLAGE_A, DISTRICT_1, world.users.operator_a)
    world.session.commit()
    world.session.add(_review(world, other.id, explanation="x" * 501))
    with pytest.raises(DataError) as excinfo:
        world.session.flush()
    world.session.rollback()
    assert excinfo.value.orig.sqlstate == "22001"
    assert "character varying(500)" in excinfo.value.orig.diag.message_primary


def test_same_pair_recorded_once(world: World, candidate: uuid.UUID) -> None:
    world.session.add(_review(world, candidate))
    world.session.commit()
    _rejected_by(
        world.session,
        _review(world, candidate),
        "uq_duplicate_reviews_business_id_candidate_business_id",
    )


def test_review_foreign_keys(world: World, candidate: uuid.UUID) -> None:
    _rejected_by(
        world.session,
        _review(world, uuid.uuid4()),
        "fk_duplicate_reviews_candidate_business_id_businesses",
    )
    _rejected_by(
        world.session,
        _review(world, candidate, decided_by=uuid.uuid4()),
        "fk_duplicate_reviews_decided_by_users",
    )


# --- form_drafts ---


def test_draft_defaults_and_nullable_business(world: World) -> None:
    draft = FormDraft(owner_user_id=world.users.operator_a.id, village_code=VILLAGE_A)
    world.session.add(draft)
    world.session.commit()
    world.session.refresh(draft)
    assert draft.business_id is None and draft.base_revision is None
    assert draft.business_payload == {} and draft.identity_payload == {}
    assert draft.revision == 1
    assert draft.created_at is not None and draft.updated_at is not None


def test_draft_stores_raw_payload_separately(world: World) -> None:
    # Nilai mentah boleh tidak valid (mis. modal berisi teks); identitas terpisah.
    draft = FormDraft(
        owner_user_id=world.users.operator_a.id,
        village_code=VILLAGE_A,
        business_id=world.businesses.a.id,
        base_revision=1,
        business_payload={"capital_idr": "dua juta"},
        identity_payload={"nik": "0999"},
    )
    world.session.add(draft)
    world.session.commit()
    world.session.expire_all()
    stored = world.session.get(FormDraft, draft.id)
    assert stored is not None
    assert stored.business_payload == {"capital_idr": "dua juta"}
    assert stored.identity_payload == {"nik": "0999"}


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"owner_user_id": uuid.uuid4()}, "fk_form_drafts_owner_user_id_users"),
        ({"village_code": "99.99.09.9999"}, "fk_form_drafts_village_code_villages"),
        ({"business_id": uuid.uuid4()}, "fk_form_drafts_business_id_businesses"),
    ],
)
def test_draft_foreign_keys(world: World, overrides: dict, constraint: str) -> None:
    values: dict = {"owner_user_id": world.users.operator_a.id, "village_code": VILLAGE_A}
    values.update(overrides)
    _rejected_by(world.session, FormDraft(**values), constraint)


# --- idempotency_keys ---


def _key(user_id: uuid.UUID, key: uuid.UUID, resource: uuid.UUID) -> IdempotencyKey:
    return IdempotencyKey(
        user_id=user_id,
        key=key,
        operation="POST /api/businesses",
        request_hash="a" * 64,
        resource_id=resource,
        response_status=201,
    )


def test_idempotency_key_unique_per_user(world: World) -> None:
    key = uuid.uuid4()
    resource = world.businesses.a.id
    world.session.add(_key(world.users.operator_a.id, key, resource))
    # Kunci yang sama milik pengguna lain diterima (PK komposit user_id + key).
    world.session.add(_key(world.users.operator_b.id, key, resource))
    world.session.commit()

    _rejected_by(
        world.session, _key(world.users.operator_a.id, key, resource), "pk_idempotency_keys"
    )


def test_idempotency_key_user_must_exist(world: World) -> None:
    _rejected_by(
        world.session,
        _key(uuid.uuid4(), uuid.uuid4(), world.businesses.a.id),
        "fk_idempotency_keys_user_id_users",
    )


def test_idempotency_keys_store_no_response_body(world: World) -> None:
    columns = {
        c["name"] for c in inspect(world.session.get_bind()).get_columns("idempotency_keys")
    }
    assert columns == {
        "user_id",
        "key",
        "operation",
        "request_hash",
        "resource_id",
        "response_status",
        "created_at",
    }
    pk = inspect(world.session.get_bind()).get_pk_constraint("idempotency_keys")
    assert pk["constrained_columns"] == ["user_id", "key"]
    nullable = world.session.execute(
        text(
            "select column_name from information_schema.columns "
            "where table_name = 'idempotency_keys' and is_nullable = 'YES'"
        )
    ).scalars().all()
    assert nullable == []
