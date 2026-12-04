"""Peringatan duplikat dalam desa dan peninjauan lanjut (T073; FR-018–FR-020, contracts §3.4)."""

import json
import uuid

from sqlalchemy import select

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.duplicates import DuplicateReview
from app.models.revisions import BusinessRevision
from tests.conftest import DISTRICT_2, VILLAGE_A, VILLAGE_B, World
from tests.integration.test_businesses import create, update_body

SENSITIVE_EXPLANATION_MARKER = [
    "Pengusaha Penjelasan Uji",
    "0999015555555555",
    "080055556666",
]


def test_same_nik_in_same_village_requires_duplicate_review_without_exposing_nik(
    world: World, as_user
) -> None:
    client = as_user(world.users.operator_a)
    # `world.businesses.a` memiliki NIK 0999010101900001 di VILLAGE_A.
    resp = create(
        client,
        nik="0999010101900001",
        owner_name="Pengusaha Berbeda",
        business_name="Usaha Berbeda",
    )
    assert resp.status_code == 409, resp.text
    err = resp.json()["error"]
    assert err["code"] == "DUPLICATE_REVIEW_REQUIRED"
    assert len(err["candidates"]) == 1
    candidate = err["candidates"][0]
    assert candidate["id"] == str(world.businesses.a.id)
    assert candidate["match_reasons"] == ["NIK_SAMA"]
    assert "nik" not in candidate
    assert "0999010101900001" not in json.dumps(err)


def test_same_owner_and_business_name_normalized_triggers_409(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    first = create(
        client,
        nik="0999010101901111",
        owner_name="Siti  Aminah",
        business_name="Tenun  Ulos",
    )
    assert first.status_code == 201, first.text

    second = create(
        client,
        nik="0999010101902222",
        owner_name="sitiaminah",
        business_name="tenunulos",
    )
    assert second.status_code == 409, second.text
    err = second.json()["error"]
    assert err["code"] == "DUPLICATE_REVIEW_REQUIRED"
    assert [c["id"] for c in err["candidates"]] == [first.json()["id"]]
    assert err["candidates"][0]["match_reasons"] == ["NAMA_SAMA"]


def test_same_nik_in_other_village_has_no_warning(world: World, as_user) -> None:
    client = as_user(world.users.operator_b)
    # NIK sama dengan usaha di desa A, tetapi dibuat oleh operator desa B.
    resp = create(
        client,
        district_code=DISTRICT_2,
        village_code=VILLAGE_B,
        nik="0999010101900001",
    )
    assert resp.status_code == 201, resp.text


def test_duplicate_ack_without_explanation_rejected_422(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    for bad_explanation in ("", "   \t "):
        resp = create(
            client,
            nik="0999010101900001",
            duplicate_ack={
                "candidate_ids": [str(world.businesses.a.id)],
                "explanation": bad_explanation,
            },
        )
        assert resp.status_code == 422, resp.text
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_duplicate_ack_with_explanation_records_review_and_audit_safely(
    world: World, as_user
) -> None:
    client = as_user(world.users.operator_a)
    explanation = f"Usaha terpisah milik {' '.join(SENSITIVE_EXPLANATION_MARKER)}"
    resp = create(
        client,
        nik="0999010101900001",
        owner_name="Pengusaha Lanjut",
        business_name="Usaha Lanjut",
        duplicate_ack={
            "candidate_ids": [str(world.businesses.a.id)],
            "explanation": explanation,
        },
    )
    assert resp.status_code == 201, resp.text
    created_id = uuid.UUID(resp.json()["id"])

    world.session.expire_all()
    reviews = world.session.scalars(
        select(DuplicateReview).where(DuplicateReview.business_id == created_id)
    ).all()
    assert len(reviews) == 1
    review = reviews[0]
    assert review.candidate_business_id == world.businesses.a.id
    assert review.match_reasons == ["NIK_SAMA"]
    assert review.decision == "LANJUT"
    assert review.explanation == explanation
    assert review.business_revision == 1
    assert review.decided_by == world.users.operator_a.id

    events = world.session.scalars(
        select(AuditEvent)
        .where(AuditEvent.business_id == created_id)
        .order_by(AuditEvent.id.asc())
    ).all()
    assert [e.action for e in events] == ["BUSINESS_CREATED", "DUPLICATE_CONTINUED"]
    assert events[1].revision_after == 1
    assert events[1].reason == "DUPLIKAT_DITINJAU"

    # Penjelasan bebas tidak muncul di kolom audit maupun respons riwayat.
    history = client.get(f"/api/businesses/{created_id}/audit-events")
    assert history.status_code == 200
    dumped_audit = json.dumps(
        [{"changes": e.changes, "reason": e.reason} for e in events], ensure_ascii=False
    ) + json.dumps(history.json(), ensure_ascii=False)
    for marker in (*SENSITIVE_EXPLANATION_MARKER, "Usaha terpisah"):
        assert marker not in dumped_audit

    # Snapshot revisi tetap utuh.
    rev = world.session.scalar(
        select(BusinessRevision).where(BusinessRevision.business_id == created_id)
    )
    assert rev is not None and rev.revision == 1

    # Kedua record tetap ada dan tidak digabung/dihapus.
    assert world.session.get(Business, world.businesses.a.id) is not None
    assert world.session.get(Business, created_id) is not None


def test_explained_pair_not_warned_again_in_either_direction_and_new_candidate_warns_only_new(
    world: World, as_user
) -> None:
    client = as_user(world.users.operator_a)
    # Buat usaha C dengan NIK sama dengan A dan jelaskan.
    c_resp = create(
        client,
        nik="0999010101900001",
        owner_name="Pengusaha C",
        business_name="Usaha C",
        duplicate_ack={
            "candidate_ids": [str(world.businesses.a.id)],
            "explanation": "Cabang terpisah dari usaha A",
        },
    )
    assert c_resp.status_code == 201
    c_detail = c_resp.json()

    # Ubah A memakai nama/NIK yang masih cocok dengan C (arah balik) -> tidak diperingatkan lagi.
    a_detail = client.get(f"/api/businesses/{world.businesses.a.id}").json()
    put_a = client.put(
        f"/api/businesses/{world.businesses.a.id}",
        json=update_body(a_detail, owner_name="Pengusaha C", business_name="Usaha C"),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert put_a.status_code == 200, put_a.text

    # Tambah usaha D cocok dengan A dan C; ack hanya A -> 409 hanya kandidat baru C.
    d_resp = create(
        client,
        nik="0999010101900001",
        owner_name="Pengusaha D",
        business_name="Usaha D",
        duplicate_ack={
            "candidate_ids": [str(world.businesses.a.id)],
            "explanation": "Baru meninjau A",
        },
    )
    assert d_resp.status_code == 409, d_resp.text
    candidates = d_resp.json()["error"]["candidates"]
    assert [c["id"] for c in candidates] == [c_detail["id"]]


def test_put_without_changing_nik_or_names_skips_duplicate_check(world: World, as_user) -> None:
    client = as_user(world.users.operator_a)
    # Buat record lain dengan NIK sama (setelah ditinjau), lalu ubah modal pada usaha A saja.
    other = create(
        client,
        nik="0999010101900001",
        owner_name="Pengusaha Lain",
        business_name="Usaha Lain",
        duplicate_ack={
            "candidate_ids": [str(world.businesses.a.id)],
            "explanation": "Sudah ditinjau",
        },
    )
    assert other.status_code == 201

    # Buat usaha E dan F dengan NIK sama lewat ORM untuk simulasi kondisi data lama.
    e = world.add_business(
        VILLAGE_A,
        world.businesses.a.district_code,
        world.users.operator_a,
        business_name="Usaha Kembar",
        owner_name="Pemilik Kembar",
        nik="0999010101903333",
    )
    f = world.add_business(
        VILLAGE_A,
        world.businesses.a.district_code,
        world.users.operator_a,
        business_name="Usaha Kembar",
        owner_name="Pemilik Kembar",
        nik="0999010101903333",
    )
    world.session.commit()

    e_detail = client.get(f"/api/businesses/{e.id}").json()
    # GET duplicate-checks menampilkan F sebelum ditinjau.
    checks = client.get(f"/api/businesses/{e.id}/duplicate-checks")
    assert checks.status_code == 200
    assert [item["id"] for item in checks.json()["items"]] == [str(f.id)]

    # PUT hanya mengubah capital_idr -> tanpa pemeriksaan duplikat.
    put = client.put(
        f"/api/businesses/{e.id}",
        json=update_body(e_detail, capital_idr=7_000_000),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert put.status_code == 200, put.text
