"""Konfirmasi batch impor dalam satu transaksi (plan alur konfirmasi; R15, R17, R19; FR-010–FR-011).

Urutan: kunci idempotensi yang sudah ada → kunci baris batch (`FOR UPDATE`) → status `PRATINJAU`
(409 `BATCH_STATE_CONFLICT`) → 0 baris `BERMASALAH` (409 `ROWS_UNRESOLVED`) → untuk setiap baris
tidak dikecualikan: usaha, identitas, revisi 1, audit `BUSINESS_CREATED`/`IMPOR_DATA`, dan
`import_rows.business_id` → batch `DIKONFIRMASI` + audit `IMPORT_COMMITTED` (hanya hitungan) → kunci
idempotensi → commit. Kegagalan apa pun membatalkan seluruhnya (sesi di-rollback oleh `get_db`).

Permintaan bersamaan dengan kunci sama: yang kedua menunggu kunci baris, lalu membaca kunci
idempotensi yang sudah tersimpan dan mendapat hasil semula. Kunci berbeda pada batch terkonfirmasi
→ 409. Usaha impor tidak berstatus terverifikasi (`last_verified_at` kosong; data-model 002 §11).

Impor ulang diperiksa ulang di bawah kunci penasihat transaksi atas SHA-256 + sheet (R19, KT-80),
sehingga dua konfirmasi bersamaan atas berkas + sheet yang sama berurutan dan yang kedua mendapat
409 `REIMPORT_CONFIRMATION_REQUIRED`. Sebelumnya, kandidat duplikat diperiksa ulang terhadap basis
data (R10): usaha yang muncul setelah pratinjau → 409 `DUPLICATE_REVIEW_REQUIRED` + `row_numbers`.
Baris berkeputusan `IMPOR_TERPISAH` dicatat sebagai `duplicate_reviews` `IMPOR` (data-model §7)
beserta audit `DUPLICATE_CONTINUED` beralasan keputusan staf; tidak ada usaha yang digabung.
"""

import uuid
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.businesses import Business
from app.models.duplicates import DuplicateReview
from app.models.idempotency import IdempotencyKey
from app.models.identity import BusinessIdentity
from app.models.imports import ImportBatch, ImportRow
from app.models.revisions import BusinessRevision
from app.models.users import User
from app.schemas.errors import AppError
from app.services import idempotency
from app.services.audit import build_changes, record_batch_event, record_event
from app.services.businesses import snapshot
from app.services.duplicates import normalize_name
from app.services.imports import duplicates as duplicate_service
from app.services.imports.batches import (
    find_confirmed,
    get_batch,
    reimport_required,
    state_conflict,
)
from app.services.imports.preview import required_fields
from app.services.quality.capital import CAPITAL_RULE_VERSION
from app.services.quality.identity_keys import identity_key
from app.services.quality.rules import load_active_rule
from app.services.quality.scale import scale_columns

MAX_LISTED_ROWS = 50


def _is_incomplete(business: Business, identity: BusinessIdentity) -> bool:
    for name in required_fields():
        source = identity if hasattr(BusinessIdentity, name) else business
        if getattr(source, name, None) is None:
            return True
    return False


def create_business_from_row(
    db: Session, batch: ImportBatch, row: ImportRow, user: User, now: datetime, *, scale_rule
) -> tuple[Business, BusinessIdentity]:
    """Tahap 1 per baris: usaha impor (ditambahkan ke sesi) dan identitasnya (belum ditambahkan).

    Skala per kriteria dihitung dari modal hasil impor; kisaran penjualan tidak diimpor sehingga
    skala menurut penjualan `KISARAN_KOSONG` (FR-027, R14).
    """
    values = row.mapped_values or {}
    business_type = values.get("business_type_raw")
    business = Business(
        id=uuid.uuid4(),
        district_code=row.district_code,
        village_code=row.village_code,
        business_name=None,
        business_name_norm=None,
        business_type_raw=business_type,
        business_type_key=identity_key(business_type),
        capital_idr=values.get("capital_idr"),
        capital_origin=values.get("capital_origin") or "IMPOR_KOSONG_SUMBER",
        capital_source_text=values.get("capital_source_text"),
        capital_rule_version=CAPITAL_RULE_VERSION,
        has_nib=values.get("has_nib"),
        nib=values.get("nib"),
        marketing_channels=[],
        training_history=[],
        operational_status="AKTIF",
        data_origin="IMPOR",
        standardization_status="SIMULASI",
        revision=1,
        created_at=now,
        created_by=user.id,
        import_batch_id=batch.id,
        import_row_id=row.id,
        **scale_columns(values.get("capital_idr"), None, scale_rule, computed_at=now),
    )
    owner_name = values.get("owner_name")
    identity = BusinessIdentity(
        business_id=business.id,
        owner_name=owner_name,
        owner_name_norm=normalize_name(owner_name),
        owner_name_key=identity_key(owner_name),
        nik=values.get("nik"),
        phone=values.get("phone"),
        address=values.get("address"),
    )
    business.import_incomplete = _is_incomplete(business, identity)
    db.add(business)
    return business, identity


def record_business_history(
    db: Session, row: ImportRow, business: Business, identity: BusinessIdentity, user: User
) -> None:
    """Tahap 2 per baris (setelah usaha tersisip): identitas, revisi 1, audit, tautan baris."""
    db.add(identity)
    business_snapshot, identity_snapshot = snapshot(business), snapshot(identity)
    db.add(
        BusinessRevision(
            business_id=business.id,
            revision=1,
            business_snapshot=business_snapshot,
            identity_snapshot=identity_snapshot,
            created_by=user.id,
        )
    )
    record_event(
        db,
        business_id=business.id,
        action="BUSINESS_CREATED",
        actor_kind="PENGGUNA",
        actor_user_id=user.id,
        revision_before=None,
        revision_after=1,
        changes=build_changes(None, {**business_snapshot, **identity_snapshot}),
        reason="IMPOR_DATA",
    )
    row.business_id = business.id


def record_duplicate_reviews(db: Session, created: list) -> None:
    """Pasangan `IMPOR` untuk baris `IMPOR_TERPISAH`; usaha lebih bawah = `business_id`."""
    by_row = {row.row_number: business.id for row, business, _identity in created}
    for row, business, _identity in created:
        if row.duplicate_decision != "IMPOR_TERPISAH" or not row.duplicate_matches:
            continue
        for match in row.duplicate_matches:
            db.add(DuplicateReview(
                business_id=business.id,
                candidate_business_id=duplicate_service.candidate_business_id(match, by_row),
                match_reasons=list(match["reasons"]),
                decision="LANJUT",
                explanation=None,
                decided_by=row.duplicate_decided_by,
                business_revision=1,
                source="IMPOR",
                import_row_id=row.id,
                continue_reason=row.duplicate_reason,
            ))
        record_event(
            db,
            business_id=business.id,
            action="DUPLICATE_CONTINUED",
            actor_kind="PENGGUNA",
            actor_user_id=row.duplicate_decided_by,
            revision_before=None,
            revision_after=1,
            changes=[],
            reason=row.duplicate_reason,
        )


def commit_batch(db: Session, user: User, batch_id: uuid.UUID, key: uuid.UUID) -> ImportBatch:
    digest = idempotency.request_hash({}, target_id=batch_id)

    def replay() -> ImportBatch | None:
        existing = idempotency.lookup_key(
            db, user_id=user.id, key=key, operation=idempotency.IMPORT_COMMIT, digest=digest
        )
        return db.get(ImportBatch, existing.resource_id) if existing else None

    if (done := replay()) is not None:
        return done
    batch = get_batch(db, batch_id, lock=True)
    if batch.status != "PRATINJAU":
        if (done := replay()) is not None:
            return done
        raise state_conflict()

    problems = db.scalars(
        select(ImportRow.row_number)
        .where(ImportRow.batch_id == batch.id, ImportRow.status == "BERMASALAH")
        .order_by(ImportRow.row_number)
    ).all()
    if problems:
        raise AppError("ROWS_UNRESOLVED",
                       extra={"row_numbers": list(problems[:MAX_LISTED_ROWS]),
                              "total": len(problems)})

    all_rows = db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id)).all()
    new_candidates = duplicate_service.new_candidate_rows(db, all_rows)
    if new_candidates:
        raise AppError("DUPLICATE_REVIEW_REQUIRED",
                       extra={"row_numbers": new_candidates[:MAX_LISTED_ROWS],
                              "total": len(new_candidates)})

    # Kunci penasihat transaksi; dilepas otomatis saat commit/rollback (R19, KT-80).
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
               {"k": f"impor:{batch.file_sha256}:{batch.sheet_name}"})
    previous = find_confirmed(db, batch.file_sha256, batch.sheet_name, exclude=batch.id)
    if previous is not None and batch.previous_batch_id != previous.id:
        raise reimport_required(db, previous)

    now = db.scalar(select(func.now()))
    scale_rule = load_active_rule(db, "SKALA_USAHA")
    rows = db.scalars(
        select(ImportRow)
        .where(ImportRow.batch_id == batch.id, ImportRow.status != "DIKECUALIKAN")
        .order_by(ImportRow.row_number)
    ).all()
    # Dua tahap flush eksplisit: FK melingkar businesses <-> import_rows membuat urutan sisip
    # otomatis SQLAlchemy tidak menjamin usaha tersisip sebelum identitas, revisi, dan audit.
    created = [
        (row, *create_business_from_row(db, batch, row, user, now, scale_rule=scale_rule))
        for row in rows
    ]
    db.flush()
    for row, business, identity in created:
        record_business_history(db, row, business, identity, user)
    record_duplicate_reviews(db, created)
    # Baris diperbarui sebelum batch menjadi final (trigger menolak perubahan baris batch final).
    db.flush()

    excluded = db.scalar(
        select(func.count()).select_from(ImportRow)
        .where(ImportRow.batch_id == batch.id, ImportRow.status == "DIKECUALIKAN")
    ) or 0
    batch.status = "DIKONFIRMASI"
    batch.created_count = len(rows)
    batch.committed_by = user.id
    batch.committed_at = now
    record_batch_event(
        db,
        import_batch_id=batch.id,
        action="IMPORT_COMMITTED",
        actor_user_id=user.id,
        counts={
            "rows_imported": len(rows),
            "rows_excluded": excluded,
            "rows_with_findings": sum(1 for r in rows if r.status == "VALID_DENGAN_TEMUAN"),
            "rows_problem": 0,
        },
    )
    db.add(IdempotencyKey(user_id=user.id, key=key, operation=idempotency.IMPORT_COMMIT,
                          request_hash=digest, resource_id=batch.id, response_status=200))
    db.commit()
    db.refresh(batch)
    return batch
