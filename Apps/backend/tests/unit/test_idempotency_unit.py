"""Uji unit idempotensi: hash kanonik, konflik kunci, dan kegagalan aksi tidak mengunci kunci."""

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.businesses import Business
from app.models.idempotency import IdempotencyKey
from app.schemas.businesses import BusinessInput
from app.schemas.errors import AppError
from app.services.idempotency import execute_idempotent, lookup_key, request_hash


def _sample_input(**overrides) -> BusinessInput:
    data = {
        "district_code": "99.99.01",
        "village_code": "99.99.01.2001",
        "owner_name": "Pengusaha Uji",
        "nik": "0999010101900001",
        "capital_idr": 1_000_000,
        "business_type_raw": "tenun",
    }
    data.update(overrides)
    return BusinessInput(**data)


class _FakeDb:
    def __init__(self, *, race_winner: IdempotencyKey | None = None) -> None:
        self.store: dict[tuple[uuid.UUID, uuid.UUID], IdempotencyKey] = {}
        self.race_winner = race_winner
        self.committed = 0
        self.rolled_back = 0

    def get(self, _model, pk):
        return self.store.get(pk)

    def add(self, obj: IdempotencyKey) -> None:
        self._pending = obj

    def commit(self) -> None:
        if self.race_winner is not None:
            self.store[(self.race_winner.user_id, self.race_winner.key)] = self.race_winner
            raise IntegrityError("dup", {}, Exception("unique"))
        self.store[(self._pending.user_id, self._pending.key)] = self._pending
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1


def test_request_hash_is_deterministic_and_sensitive_to_target() -> None:
    a = _sample_input()
    b = _sample_input(capital_idr=2_000_000)
    t1 = uuid.uuid4()
    t2 = uuid.uuid4()

    assert request_hash(a) == request_hash(_sample_input())
    assert request_hash(a) != request_hash(b)
    assert request_hash(a, target_id=t1) != request_hash(a, target_id=t2)


def test_lookup_key_rejects_mismatched_operation_or_hash() -> None:
    db = _FakeDb()
    user_id = uuid.uuid4()
    key = uuid.uuid4()
    db.store[(user_id, key)] = IdempotencyKey(
        user_id=user_id,
        key=key,
        operation="POST /api/businesses",
        request_hash="abc",
        resource_id=uuid.uuid4(),
        response_status=201,
    )

    assert (
        lookup_key(db, user_id=user_id, key=key, operation="POST /api/businesses", digest="abc")
        is not None
    )

    with pytest.raises(AppError) as err1:
        lookup_key(
            db,
            user_id=user_id,
            key=key,
            operation="PUT /api/businesses/{business_id}",
            digest="abc",
        )
    assert err1.value.code == "IDEMPOTENCY_KEY_REUSED"

    with pytest.raises(AppError) as err2:
        lookup_key(db, user_id=user_id, key=key, operation="POST /api/businesses", digest="xyz")
    assert err2.value.code == "IDEMPOTENCY_KEY_REUSED"


def test_execute_idempotent_replays_and_does_not_lock_on_error() -> None:
    db = _FakeDb()
    user_id = uuid.uuid4()
    key = uuid.uuid4()
    digest = request_hash(_sample_input())

    # Aksi gagal (mis. 422 domain) -> tidak menyimpan kunci.
    def fail() -> Business:
        raise AppError("VALIDATION_ERROR")

    with pytest.raises(AppError):
        execute_idempotent(
            db,  # type: ignore[arg-type]
            user_id=user_id,
            key=key,
            operation="POST /api/businesses",
            digest=digest,
            response_status=201,
            action=fail,
        )
    assert db.store == {}

    # Coba lagi dengan kunci sama dan berhasil -> tersimpan sekali; panggilan kedua hanya replay.
    calls = 0
    created_id = uuid.uuid4()

    def succeed() -> Business:
        nonlocal calls
        calls += 1
        return Business(id=created_id, district_code="99.99.01", village_code="99.99.01.2001")

    first = execute_idempotent(
        db,  # type: ignore[arg-type]
        user_id=user_id,
        key=key,
        operation="POST /api/businesses",
        digest=digest,
        response_status=201,
        action=succeed,
    )
    second = execute_idempotent(
        db,  # type: ignore[arg-type]
        user_id=user_id,
        key=key,
        operation="POST /api/businesses",
        digest=digest,
        response_status=201,
        action=succeed,
    )
    assert first == (created_id, 201)
    assert second == (created_id, 201)
    assert calls == 1 and db.committed == 1


def test_execute_idempotent_handles_concurrent_winner() -> None:
    user_id = uuid.uuid4()
    key = uuid.uuid4()
    digest = request_hash(_sample_input())
    winner_id = uuid.uuid4()
    db = _FakeDb(
        race_winner=IdempotencyKey(
            user_id=user_id,
            key=key,
            operation="POST /api/businesses",
            request_hash=digest,
            resource_id=winner_id,
            response_status=201,
        )
    )
    res = execute_idempotent(
        db,  # type: ignore[arg-type]
        user_id=user_id,
        key=key,
        operation="POST /api/businesses",
        digest=digest,
        response_status=201,
        action=lambda: Business(
            id=uuid.uuid4(), district_code="99.99.01", village_code="99.99.01.2001"
        ),
    )
    assert res == (winner_id, 201)
    assert db.rolled_back == 1
