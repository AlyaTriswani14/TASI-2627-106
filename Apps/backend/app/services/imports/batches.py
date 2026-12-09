"""Batch impor: unggah, daftar/detail, header, pratinjau, dan aksi baris (contracts 002 §3.1; T039).

Semua perubahan batch berstatus `UNGGAHAN`/`PRATINJAU` mengunci baris batch (`FOR UPDATE`) agar
koreksi, pembangunan ulang pratinjau, dan konfirmasi tidak saling menimpa. Nama berkas tidak pernah
dicatat di log atau audit. Impor ulang (US2, R19) dideteksi atas SHA-256 + sheet terhadap batch
`DIKONFIRMASI`; pembatalan (R21) menghapus berkas dan baris. Duplikat (US3) belum dibangun di sini.
"""

import hashlib
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditEvent
from app.models.businesses import Business
from app.models.imports import ImportBatch, ImportRow, ImportSourceFile
from app.models.rules import RuleVersion
from app.models.users import User
from app.schemas.errors import AppError, FieldError
from app.schemas.imports import (
    BatchEvent,
    ChooseVillage,
    ColumnOut,
    DuplicateExclude,
    DuplicateSeparate,
    EmptyCapital,
    Exclude,
    FillCapital,
    HeaderOut,
    ImportBatchDetail,
    ImportBatchListItem,
    ImportBatchOut,
    ImportRowOut,
    ImportSourceOut,
    Include,
    PreviewInput,
    PreviousBatch,
    SheetOut,
    UserRef,
)
from app.services import audit as audit_service
from app.services import idempotency
from app.services.imports import duplicates as duplicate_service
from app.services.imports import preview as preview_service
from app.services.imports.mapping import suggest_mapping
from app.services.imports.xlsx_reader import (
    FileRejected,
    header_columns,
    read_workbook,
    sheet_summaries,
)
from app.services.quality.findings import finding_message

EDITABLE = ("UNGGAHAN", "PRATINJAU")


def state_conflict() -> AppError:
    return AppError("BATCH_STATE_CONFLICT")


# --- Keluaran ------------------------------------------------------------------------------------


def _users(db: Session, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, User]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    return {u.id: u for u in db.scalars(select(User).where(User.id.in_(wanted)))}


def _ref(users: dict[uuid.UUID, User], user_id: uuid.UUID | None) -> UserRef | None:
    if user_id is None or user_id not in users:
        return None
    return UserRef(id=user_id, display_name=users[user_id].display_name)


# --- Impor ulang (R19) ---------------------------------------------------------------------------


def find_confirmed(
    db: Session, sha256: str, sheet_name: str | None, *, exclude: uuid.UUID | None = None
) -> ImportBatch | None:
    """Batch `DIKONFIRMASI` terbaru dengan SHA-256 + sheet sama (`ix_import_batches_reimport`)."""
    if sheet_name is None:
        return None
    stmt = select(ImportBatch).where(
        ImportBatch.status == "DIKONFIRMASI",
        ImportBatch.file_sha256 == sha256,
        ImportBatch.sheet_name == sheet_name,
    )
    if exclude is not None:
        stmt = stmt.where(ImportBatch.id != exclude)
    return db.scalar(stmt.order_by(ImportBatch.committed_at.desc(), ImportBatch.id).limit(1))


def previous_out(db: Session, previous: ImportBatch | None) -> PreviousBatch | None:
    if previous is None:
        return None
    committer = db.get(User, previous.committed_by)
    return PreviousBatch(
        id=previous.id,
        committed_at=previous.committed_at,
        committed_by={"display_name": committer.display_name if committer else ""},
        created_count=previous.created_count,
    )


def reimport_required(db: Session, previous: ImportBatch) -> AppError:
    return AppError("REIMPORT_CONFIRMATION_REQUIRED",
                    extra={"previous_batch": previous_out(db, previous).model_dump(mode="json")})


def _list_fields(db: Session, batch: ImportBatch, users: dict[uuid.UUID, User]) -> dict:
    rule_label = (
        db.scalar(select(RuleVersion.version_label)
                  .where(RuleVersion.id == batch.capital_rule_version_id))
        if batch.capital_rule_version_id else None
    )
    return {
        "id": batch.id,
        "status": batch.status,
        "file_name": batch.file_name,
        "file_sha256": batch.file_sha256,
        "file_size": batch.file_size,
        "sheet_name": batch.sheet_name,
        "header_row": batch.header_row,
        "summary": batch.summary or {},
        "previous_batch": previous_out(
            db, db.get(ImportBatch, batch.previous_batch_id) if batch.previous_batch_id else None
        ),
        "reimport_reason": batch.reimport_reason,
        "uploaded_by": _ref(users, batch.uploaded_by),
        "uploaded_at": batch.uploaded_at,
        "committed_by": _ref(users, batch.committed_by),
        "committed_at": batch.committed_at,
        "created_count": batch.created_count,
        "capital_rule_version": rule_label,
        "synonyms_version": batch.synonyms_version,
    }


def batch_list_item(db: Session, batch: ImportBatch) -> ImportBatchListItem:
    users = _users(db, (batch.uploaded_by, batch.committed_by))
    return ImportBatchListItem(**_list_fields(db, batch, users))


def batch_out(db: Session, batch: ImportBatch) -> ImportBatchOut:
    users = _users(db, (batch.uploaded_by, batch.committed_by))
    return ImportBatchOut(
        **_list_fields(db, batch, users),
        sheets=[
            SheetOut(**sheet, previously_imported=previous_out(
                db, find_confirmed(db, batch.file_sha256, sheet["name"], exclude=batch.id)
            ))
            for sheet in batch.sheets
        ],
        mapping=batch.mapping,
    )


def batch_detail(db: Session, batch: ImportBatch) -> ImportBatchDetail:
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.import_batch_id == batch.id).order_by(AuditEvent.id)
    ).all()
    actors = _users(db, (e.actor_user_id for e in events))
    return ImportBatchDetail(
        **batch_out(db, batch).model_dump(),
        events=[
            BatchEvent(
                action=e.action,
                action_label=audit_service.action_label(e.action),
                actor=audit_service.actor_info(
                    e.actor_kind, e.actor_user_id,
                    actors[e.actor_user_id].display_name if e.actor_user_id in actors else None,
                ),
                occurred_at=e.occurred_at,
                counts={c["field"]: c["count"] for c in e.changes or []},
                reason=e.reason,
                reason_label=audit_service.reason_label(e.reason),
            )
            for e in events
        ],
    )


def row_out(row: ImportRow) -> ImportRowOut:
    return ImportRowOut(
        row_number=row.row_number,
        status=row.status,
        source=row.source_cells,
        mapped=row.mapped_values or {},
        findings=[{**f, "message": finding_message(f["code"])} for f in row.findings or []],
        corrections=row.corrections or [],
        duplicate_matches=row.duplicate_matches or [],
        duplicate_decision=row.duplicate_decision,
    )


# --- Unggah --------------------------------------------------------------------------------------


def _create_batch(db: Session, user: User, data: bytes, file_name: str, digest: str) -> ImportBatch:
    try:
        sheets = sheet_summaries(read_workbook(data))
    except FileRejected as exc:
        raise AppError.file_rejected(exc.reason) from None
    batch = ImportBatch(
        id=uuid.uuid4(),
        status="UNGGAHAN",
        file_name=file_name,
        file_sha256=digest,
        file_size=len(data),
        sheets=sheets,
        summary={},
        uploaded_by=user.id,
    )
    db.add(batch)
    db.flush()
    db.add(ImportSourceFile(batch_id=batch.id, content=data, sha256=digest, size=len(data)))
    audit_service.record_batch_event(
        db, import_batch_id=batch.id, action="IMPORT_UPLOADED", actor_user_id=user.id
    )
    return batch


def upload(db: Session, user: User, data: bytes, file_name: str, key: uuid.UUID) -> ImportBatch:
    """Buat batch sekali per `Idempotency-Key`; pengulangan mengembalikan batch semula."""
    digest = hashlib.sha256(data).hexdigest()
    request = idempotency.request_hash({"sha256": digest, "file_name": file_name})
    batch_id, _ = idempotency.execute_idempotent(
        db,
        user_id=user.id,
        key=key,
        operation=idempotency.IMPORT_UPLOAD,
        digest=request,
        response_status=201,
        action=lambda: _create_batch(db, user, data, file_name, digest),
    )
    return db.get(ImportBatch, batch_id)


# --- Baca ----------------------------------------------------------------------------------------


def get_batch(db: Session, batch_id: uuid.UUID, *, lock: bool = False) -> ImportBatch:
    stmt = select(ImportBatch).where(ImportBatch.id == batch_id)
    if lock:
        stmt = stmt.with_for_update()
    batch = db.scalar(stmt)
    if batch is None:
        raise AppError.not_found(reason="batch_tidak_ada")
    return batch


def list_batches(
    db: Session, *, status: str | None, page: int, page_size: int
) -> tuple[list[ImportBatch], int]:
    stmt = select(ImportBatch)
    if status:
        stmt = stmt.where(ImportBatch.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(ImportBatch.uploaded_at.desc(), ImportBatch.id)
        .limit(page_size).offset((page - 1) * page_size)
    ).all()
    return list(items), total


def rows_page(
    db: Session, batch: ImportBatch, *, statuses: list[str], page: int, page_size: int
) -> tuple[list[ImportRow], int]:
    stmt = select(ImportRow).where(ImportRow.batch_id == batch.id)
    if statuses:
        stmt = stmt.where(ImportRow.status.in_(statuses))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ImportRow.row_number).limit(page_size).offset((page - 1) * page_size)
    ).all()
    return list(rows), total


# --- Header dan pratinjau ------------------------------------------------------------------------


def header_info(db: Session, batch: ImportBatch, sheet_name: str, header_row: int) -> HeaderOut:
    """Kolom dan usulan pemetaan; tidak menulis apa pun."""
    if batch.status not in EDITABLE:
        raise state_conflict()
    sheet = preview_service.load_sheet(db, batch, sheet_name)
    columns = header_columns(sheet, header_row)
    mapping, duplicates = suggest_mapping(columns)
    return HeaderOut(
        columns=[ColumnOut(**c) for c in columns],
        suggested_mapping=mapping,
        unmapped_duplicates=duplicates,
        reimport=previous_out(db, find_confirmed(db, batch.file_sha256, sheet_name,
                                                 exclude=batch.id)),
    )


def _apply_reimport_decision(db: Session, user: User, batch: ImportBatch,
                             payload: PreviewInput) -> None:
    """409 tanpa `reimport_ack` bila berkas + sheet pernah dikonfirmasi (R19).

    Persetujuan atas batch terdahulu yang sama diaudit sekali saja.
    """
    previous = find_confirmed(db, batch.file_sha256, payload.sheet_name, exclude=batch.id)
    if previous is None:
        batch.previous_batch_id, batch.reimport_reason = None, None
        return
    if batch.previous_batch_id == previous.id:
        return
    if payload.reimport_ack is None:
        raise reimport_required(db, previous)
    batch.previous_batch_id = previous.id
    batch.reimport_reason = payload.reimport_ack.reason
    audit_service.record_batch_event(
        db, import_batch_id=batch.id, action="IMPORT_REIMPORT_CONTINUED",
        actor_user_id=user.id, reason=payload.reimport_ack.reason,
    )


def build_preview(
    db: Session, user: User, batch_id: uuid.UUID, payload: PreviewInput
) -> tuple[ImportBatch, int, int]:
    batch = get_batch(db, batch_id, lock=True)
    if batch.status not in EDITABLE:
        raise state_conflict()
    _apply_reimport_decision(db, user, batch, payload)
    stale, cancelled = preview_service.build_preview(
        db, batch, sheet_name=payload.sheet_name, header_row=payload.header_row,
        mapping=payload.mapping,
    )
    db.commit()
    db.refresh(batch)
    return batch, stale, cancelled


def stale_count(db: Session, batch: ImportBatch) -> int:
    rows = db.scalars(select(ImportRow.corrections).where(ImportRow.batch_id == batch.id))
    return sum(1 for corrections in rows for c in corrections or []
               if c.get("stale") and not c.get("cancelled"))


# --- Aksi baris ----------------------------------------------------------------------------------


def _invalid(field_name: str, message: str) -> AppError:
    return AppError("VALIDATION_ERROR", fields=[FieldError(field=field_name, message=message)])


def _correction(
    user: User, batch: ImportBatch, field_name: str, action: str, value: object
) -> dict:
    return {"field": field_name, "action": action, "value": value, "by": str(user.id),
            "at": datetime.now(UTC).isoformat(), "stale": False, "cancelled": False,
            "columns": preview_service.correction_columns(field_name, batch.mapping or {})}


def _source_region_key(batch: ImportBatch, row: ImportRow) -> tuple[str, str]:
    mapping = batch.mapping or {}

    def text(attribute: str) -> str:
        cell = row.source_cells.get(mapping.get(attribute, ""))
        return preview_service.region_key(str(cell["v"]) if cell and cell.get("v") else "")

    return text("village"), text("district")


def _clear_duplicate_decision(row: ImportRow) -> None:
    row.duplicate_decision = row.duplicate_reason = None
    row.duplicate_decided_by = row.duplicate_decided_at = None


def apply_row_action(
    db: Session, user: User, batch_id: uuid.UUID, row_number: int, action
) -> tuple[list[ImportRow], dict]:
    batch = get_batch(db, batch_id, lock=True)
    if batch.status != "PRATINJAU":
        raise state_conflict()
    row = db.scalar(select(ImportRow).where(ImportRow.batch_id == batch.id,
                                            ImportRow.row_number == row_number))
    if row is None:
        raise AppError.not_found(reason="baris_tidak_ada")
    regions = preview_service.RegionIndex.from_db(db)
    targets = [row]

    if isinstance(action, ChooseVillage):
        if action.village_code not in regions.village_district:
            raise _invalid("village_code", "Desa tidak ada pada referensi wilayah aktif.")
        if action.apply_to_same_source:
            key = _source_region_key(batch, row)
            others = db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id,
                                                        ImportRow.id != row.id))
            targets += [r for r in others if _source_region_key(batch, r) == key]
        entry = _correction(user, batch, "village", "PILIH_DESA", action.village_code)
        for target in targets:
            target.corrections = [*(target.corrections or []), dict(entry)]
    elif isinstance(action, (FillCapital, EmptyCapital)):
        if "capital" not in (batch.mapping or {}):
            raise _invalid("action", "Kolom modal belum dipetakan.")
        if isinstance(action, FillCapital):
            entry = _correction(user, batch, "capital", "ISI_MODAL", action.capital_idr)
        else:
            entry = _correction(user, batch, "capital", "MODAL_KOSONG", None)
        row.corrections = [*(row.corrections or []), entry]
    elif isinstance(action, Exclude):
        if row.excluded_by is None:
            row.excluded_by, row.excluded_at = user.id, func.now()
    elif isinstance(action, Include):
        row.excluded_by, row.excluded_at = None, None
        if row.duplicate_decision == "KECUALIKAN":
            _clear_duplicate_decision(row)
    elif isinstance(action, (DuplicateSeparate, DuplicateExclude)):
        # Baris dikecualikan tidak punya kandidat; batalkan pengecualian lebih dulu.
        if not row.duplicate_matches:
            raise _invalid("action", "Baris ini tidak memiliki kandidat duplikat.")
        row.duplicate_decided_by, row.duplicate_decided_at = user.id, func.now()
        if isinstance(action, DuplicateSeparate):
            row.duplicate_decision, row.duplicate_reason = "IMPOR_TERPISAH", action.reason
            row.excluded_by, row.excluded_at = None, None
        else:
            row.duplicate_decision, row.duplicate_reason = "KECUALIKAN", None
            if row.excluded_by is None:
                row.excluded_by, row.excluded_at = user.id, func.now()

    for target in targets:
        preview_service.evaluate_stored_row(target, batch, regions)
    db.flush()
    # Kecualikan/batal dan koreksi desa mengubah pasangan baris lain: hitung ulang seluruh batch.
    all_rows = db.scalars(select(ImportRow).where(ImportRow.batch_id == batch.id)).all()
    duplicate_service.refresh_batch(db, all_rows)
    db.flush()
    summary = preview_service.refresh_summary(db, batch)
    db.commit()
    targets.sort(key=lambda r: r.row_number)
    for target in targets:
        db.refresh(target)
    return targets, summary


# --- Pembatalan dan snapshot (R21, FR-014, FR-016) ----------------------------------------------


def cancel_batch(db: Session, user: User, batch_id: uuid.UUID) -> None:
    """Satu transaksi: hapus baris dan berkas, kosongkan nama berkas dan pemetaan, audit (R21).

    Baris dan berkas dihapus selagi batch masih `UNGGAHAN`/`PRATINJAU` (trigger menolak perubahan
    setelah batch final). SHA-256, sheet, pengunggah, waktu, dan ringkasan dipertahankan.
    """
    batch = get_batch(db, batch_id, lock=True)
    if batch.status not in EDITABLE:
        raise state_conflict()
    db.execute(delete(ImportRow).where(ImportRow.batch_id == batch.id))
    db.execute(delete(ImportSourceFile).where(ImportSourceFile.batch_id == batch.id))
    db.flush()
    batch.status = "DIBATALKAN"
    batch.file_name = None
    batch.mapping = None
    batch.header_columns = None
    batch.cancelled_by = user.id
    batch.cancelled_at = func.now()
    audit_service.record_batch_event(
        db, import_batch_id=batch.id, action="IMPORT_CANCELLED", actor_user_id=user.id
    )
    db.commit()


def source_file(db: Session, batch_id: uuid.UUID) -> tuple[ImportSourceFile, str]:
    """Berkas asli batch tidak dibatalkan; 404 untuk batch dibatalkan atau tidak ada."""
    batch = get_batch(db, batch_id)
    stored = db.get(ImportSourceFile, batch.id) if batch.status != "DIBATALKAN" else None
    if stored is None:
        raise AppError.not_found(reason="berkas_tidak_ada")
    return stored, f"impor-{batch.id}.xlsx"


def import_source(db: Session, business_id: uuid.UUID) -> ImportSourceOut:
    """Nilai sumber baris asal usaha impor (contracts 002 §3.2); 404 untuk usaha formulir."""
    business = db.get(Business, business_id)
    if business is None or business.import_row_id is None:
        raise AppError.not_found(reason="bukan_usaha_impor")
    row = db.get(ImportRow, business.import_row_id)
    batch = db.get(ImportBatch, business.import_batch_id)
    return ImportSourceOut(
        batch_id=batch.id,
        sheet_name=batch.sheet_name,
        row_number=row.row_number,
        source=row.source_cells,
        header_columns=batch.header_columns or [],
        mapping=batch.mapping or {},
        corrections=row.corrections or [],
        capital_source_text=business.capital_source_text,
    )
