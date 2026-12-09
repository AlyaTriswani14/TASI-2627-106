"""Evaluasi baris dan pembangunan pratinjau impor (research R5, R6, R9; FR-005–FR-009; T038).

Bagian murni (`RegionIndex`, `evaluate_row`, `reconcile_corrections`, `summarize`) tidak
menyentuh basis data. `build_preview` menulis `import_rows` dan ringkasan batch:

- Sheet atau baris header berubah (atau baris belum ada): baris dibangun ulang dari berkas
  tersimpan; `source_cells` disisipkan sekali dan tidak pernah diubah.
- Hanya pemetaan berubah: baris dihitung ulang dari `source_cells`. Koreksi ditandai `stale`
  bila atributnya tidak lagi dipetakan (dapat berlaku lagi bila dipetakan ke kolom yang sama),
  dan dibatalkan permanen (`cancelled`) bila atributnya dipetakan ke kolom sumber lain
  (KT-87 revisi). Entri koreksi tidak pernah dihapus.

Aturan per atribut mengikuti data-model 002 §11. Nilai yang tidak valid tidak pernah dipotong atau
dipindahkan; hanya temuan yang dicatat. Setelah evaluasi per baris, kandidat duplikat seluruh batch
dihitung ulang (`duplicates.refresh_batch`, R10) dan menambah temuan `DUPLIKAT_*`.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.imports import ImportBatch, ImportRow, ImportSourceFile
from app.models.wilayah import District, ReferenceVersion, Village
from app.schemas.errors import AppError, FieldError
from app.services.imports import duplicates
from app.services.imports.mapping import synonyms_version, validate_mapping
from app.services.imports.xlsx_reader import (
    FileRejected,
    data_rows,
    header_columns,
    read_workbook,
)
from app.services.quality import capital as cap
from app.services.quality.findings import make_finding, row_status
from app.services.quality.rules import load_active_rule
from app.settings import get_settings

TEXT_LIMITS = {"owner_name": 150, "address": 500, "business_type": 200}
# Atribut wajib aktif (REQUIRED_SUBMIT_FIELDS fitur 001) → kunci pemetaan.
REQUIRED_FIELD_ATTRIBUTE = {
    "owner_name": "owner_name",
    "nik": "nik",
    "business_type_raw": "business_type",
    "capital_idr": "capital",
    "address": "address",
    "phone": "phone",
    "nib": "nib",
}
# Atribut yang dapat dikoreksi staf → atribut pemetaan yang harus ada agar koreksi berlaku.
CORRECTION_ATTRIBUTE = {"village": "village", "capital": "capital"}
# Kolom sumber yang menjadi dasar koreksi; bila salah satunya dipindah, koreksi dibatalkan.
CORRECTION_SOURCE_ATTRIBUTES = {"village": ("village", "district"), "capital": ("capital",)}
CANCEL_MAPPING_MOVED = "PEMETAAN_DIPINDAH"
CAPITAL_PROBLEM_CODES = {
    cap.AMBIGU: "MODAL_AMBIGU",
    cap.NEGATIF: "MODAL_NEGATIF",
    cap.BUKAN_ANGKA: "MODAL_BUKAN_ANGKA",
    cap.RUMUS_TANPA_NILAI: "RUMUS_TANPA_NILAI",
}
CAPITAL_SOURCE_LIMIT = 100
_SCIENTIFIC = re.compile(r"[+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+")
_PHONE = re.compile(r"\+?\d+")
SUMMARY_KEYS = {
    "VALID": "valid",
    "VALID_DENGAN_TEMUAN": "valid_with_findings",
    "BERMASALAH": "problem",
    "DIKECUALIKAN": "excluded",
}


def region_key(text: str | None) -> str:
    """Huruf besar/kecil dan spasi diabaikan; awalan dan tanda baca dipertahankan (R5)."""
    return " ".join((text or "").split()).casefold()


@dataclass
class RegionIndex:
    districts: dict[str, str]
    villages: list[tuple[str, str, str]]
    _district_by_key: dict[str, str] = field(init=False, repr=False)
    _villages_by_key: dict[str, list[tuple[str, str]]] = field(init=False, repr=False)
    village_district: dict[str, str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._district_by_key = {region_key(name): code for code, name in self.districts.items()}
        self._villages_by_key = {}
        self.village_district = {}
        for code, district_code, name in self.villages:
            self._villages_by_key.setdefault(region_key(name), []).append((code, district_code))
            self.village_district[code] = district_code

    @classmethod
    def from_db(cls, db: Session) -> "RegionIndex":
        active = (
            select(ReferenceVersion.id)
            .where(ReferenceVersion.kind == "WILAYAH", ReferenceVersion.is_active.is_(True))
            .scalar_subquery()
        )
        districts = dict(
            db.execute(select(District.code, District.name)
                       .where(District.reference_version_id == active)).all()
        )
        villages = [
            tuple(row) for row in db.execute(
                select(Village.code, Village.district_code, Village.name)
                .where(Village.reference_version_id == active)
            ).all()
        ]
        return cls(districts=districts, villages=villages)

    def match(self, village: str | None, district: str | None) -> tuple[str | None, str | None,
                                                                         str | None]:
        """`(kode desa, kode kecamatan, kode temuan atau None)`."""
        district_code = self._district_by_key.get(region_key(district))
        candidates = self._villages_by_key.get(region_key(village), [])
        if not region_key(village) or district_code is None or not candidates:
            return None, None, "WILAYAH_TIDAK_DITEMUKAN"
        for code, village_district in candidates:
            if village_district == district_code:
                return code, district_code, None
        return None, None, "WILAYAH_TIDAK_COCOK"


@dataclass
class RowResult:
    status: str
    findings: list[dict]
    mapped_values: dict
    village_code: str | None
    district_code: str | None
    source_no: str | None


def _value(cell: dict | None) -> str | None:
    if cell is None or cell.get("v") is None:
        return None
    text = str(cell["v"]).strip()
    return text or None


def _digits_field(cell: dict | None, pattern: re.Pattern[str]) -> tuple[str | None, str | None]:
    """Nilai teks identitas (NIK/NIB/telepon): `(nilai sah, kode temuan)`."""
    text = _value(cell)
    if text is None:
        return None, "ATRIBUT_KOSONG"
    if cell["t"] == "n" or _SCIENTIFIC.fullmatch(text):
        return None, "FORMAT_TIDAK_VALID_ANGKA_EXCEL"
    if cell["t"] != "s" or not pattern.fullmatch(text):
        return None, "FORMAT_TIDAK_VALID"
    return text, None


def _active_corrections(corrections: Iterable[dict]) -> dict[str, dict]:
    """Koreksi terakhir yang tidak usang dan tidak dibatalkan per atribut."""
    latest: dict[str, dict] = {}
    for correction in corrections:
        if not correction.get("stale") and not correction.get("cancelled"):
            latest[correction["field"]] = correction
    return latest


def evaluate_row(
    cells: dict[str, dict],
    mapping: dict[str, str],
    regions: RegionIndex,
    *,
    required_fields: Sequence[str],
    corrections: Iterable[dict] = (),
    excluded: bool = False,
) -> RowResult:
    findings: list[dict] = []
    values: dict = {}

    def cell(attribute: str) -> dict | None:
        column = mapping.get(attribute)
        return cells.get(column) if column else None

    def add(field_name: str, code: str) -> None:
        findings.append(make_finding(field_name, code))

    # Nama pengusaha dan jenis usaha: keduanya kosong → bermasalah (R6).
    name_text, type_text = _value(cell("owner_name")), _value(cell("business_type"))
    both_empty = name_text is None and type_text is None
    if both_empty:
        add("owner_name", "NAMA_DAN_JENIS_KOSONG")
    for attribute, target in (("owner_name", "owner_name"), ("address", "address"),
                              ("business_type", "business_type_raw")):
        if attribute not in mapping:
            continue
        text = _value(cell(attribute))
        if text is None:
            if not (both_empty and attribute in ("owner_name", "business_type")):
                add(attribute, "ATRIBUT_KOSONG")
        elif len(text) > TEXT_LIMITS[attribute]:
            add(attribute, "TEKS_TERLALU_PANJANG")
            text = None
        values[target] = text

    if "nik" in mapping:
        values["nik"], code = _digits_field(cell("nik"), re.compile(r"\d{16}"))
        if code:
            add("nik", code)
    if "nib" in mapping:
        nib, code = _digits_field(cell("nib"), re.compile(r"\d{13}"))
        values["nib"], values["has_nib"] = nib, (True if nib else None)
        if code:
            add("nib", code)
    if "phone" in mapping:
        phone, code = _digits_field(cell("phone"), _PHONE)
        if phone is not None and len(phone) > 20:
            phone, code = None, "FORMAT_TIDAK_VALID"
        values["phone"] = phone
        if code:
            add("phone", code)

    active = _active_corrections(corrections)

    # Wilayah (R5) dan koreksi desa.
    village_code, district_code, region_code = regions.match(
        _value(cell("village")), _value(cell("district"))
    )
    village_fix = active.get("village")
    if village_fix and village_fix["value"] in regions.village_district:
        village_code = village_fix["value"]
        district_code = regions.village_district[village_code]
        add("village", "WILAYAH_DIKOREKSI")
    elif region_code:
        add("village", region_code)
    values["village_code"], values["district_code"] = village_code, district_code

    # Modal (R12) dan koreksi modal.
    if "capital" in mapping:
        source = cell("capital")
        raw = source.get("v") if source else None
        values["capital_source_text"] = (
            str(raw) if raw is not None and source["t"] in ("s", "n")
            and len(str(raw)) <= CAPITAL_SOURCE_LIMIT else None
        )
        capital_fix = active.get("capital")
        if capital_fix and capital_fix["action"] == "ISI_MODAL":
            values["capital_idr"], values["capital_origin"] = (
                int(capital_fix["value"]), "IMPOR_KOREKSI_STAF"
            )
            add("capital", "MODAL_DIKOREKSI")
        elif capital_fix and capital_fix["action"] == "MODAL_KOSONG":
            values["capital_idr"], values["capital_origin"] = None, "IMPOR_DIKOSONGKAN_STAF"
            add("capital", "MODAL_DIKOSONGKAN_STAF")
        else:
            status, amount = cap.normalize_capital(source)
            values["capital_idr"] = amount
            if status == cap.OK:
                values["capital_origin"] = "IMPOR_ANGKA_SUMBER"
            elif status == cap.NORMALISASI:
                values["capital_origin"] = "IMPOR_NORMALISASI"
                add("capital", "MODAL_DINORMALISASI")
            elif status == cap.KOSONG:
                values["capital_origin"] = "IMPOR_KOSONG_SUMBER"
                add("capital", "ATRIBUT_KOSONG")
            else:
                values["capital_origin"] = None
                add("capital", CAPITAL_PROBLEM_CODES[status])

    for required in required_fields:
        attribute = REQUIRED_FIELD_ATTRIBUTE.get(required)
        if attribute and attribute not in mapping:
            add(attribute, "ATRIBUT_TIDAK_ADA_DI_SUMBER")

    return RowResult(
        status=row_status(findings, excluded=excluded),
        findings=findings,
        mapped_values=values,
        village_code=village_code,
        district_code=district_code,
        source_no=_value(cell("no")),
    )


def correction_columns(field_name: str, mapping: dict[str, str]) -> dict[str, str | None]:
    """Kolom sumber dasar koreksi pada saat koreksi dibuat (disimpan di entri koreksi)."""
    attributes = CORRECTION_SOURCE_ATTRIBUTES.get(field_name, (field_name,))
    return {attribute: mapping.get(attribute) for attribute in attributes}


def reconcile_corrections(
    corrections: list[dict], old_mapping: dict[str, str], new_mapping: dict[str, str]
) -> tuple[list[dict], int, int]:
    """Sesuaikan koreksi dengan pemetaan baru (KT-87 revisi).

    Kembalikan `(koreksi, jumlah usang, jumlah yang baru dibatalkan)`. Koreksi dibatalkan bila
    salah satu atribut dasarnya kini dipetakan ke kolom berbeda dari kolom saat koreksi dibuat
    (`columns`; entri lama tanpa `columns` dibandingkan dengan pemetaan sebelumnya). Pembatalan
    permanen. Koreksi yang atribut utamanya tidak dipetakan ditandai usang.
    """
    updated: list[dict] = []
    stale_count = cancelled_now = 0
    for correction in corrections:
        field_name = correction["field"]
        entry = {**correction, "cancelled": bool(correction.get("cancelled"))}
        if entry["cancelled"]:
            entry["stale"] = False
            updated.append(entry)
            continue
        reference = correction.get("columns") or correction_columns(field_name, old_mapping)
        entry["columns"] = reference  # entri lama: kolom dasar direkam sekali di sini
        moved = any(
            new_mapping.get(attribute) is not None
            and new_mapping.get(attribute) != reference.get(attribute)
            for attribute in CORRECTION_SOURCE_ATTRIBUTES.get(field_name, (field_name,))
        )
        if moved:
            entry.update(stale=False, cancelled=True, cancelled_reason=CANCEL_MAPPING_MOVED)
            cancelled_now += 1
        else:
            attribute = CORRECTION_ATTRIBUTE.get(field_name, field_name)
            entry["stale"] = attribute not in new_mapping
            stale_count += entry["stale"]
        updated.append(entry)
    return updated, stale_count, cancelled_now


def summarize(statuses: Iterable[str], skipped_blank: int) -> dict[str, int]:
    summary = dict.fromkeys(SUMMARY_KEYS.values(), 0)
    for status in statuses:
        summary[SUMMARY_KEYS[status]] += 1
    summary["skipped_blank"] = skipped_blank
    return summary


# --- Basis data ---------------------------------------------------------------------------------


def required_fields() -> tuple[str, ...]:
    return tuple(get_settings().REQUIRED_SUBMIT_FIELDS)


def apply_result(row: ImportRow, result: RowResult) -> None:
    row.status = result.status
    row.findings = result.findings
    row.mapped_values = result.mapped_values
    row.village_code = result.village_code
    row.district_code = result.district_code
    row.source_no = result.source_no


def evaluate_stored_row(row: ImportRow, batch: ImportBatch, regions: RegionIndex) -> None:
    apply_result(
        row,
        evaluate_row(
            row.source_cells, batch.mapping or {}, regions,
            required_fields=required_fields(), corrections=row.corrections,
            excluded=row.excluded_by is not None,
        ),
    )


def refresh_summary(db: Session, batch: ImportBatch) -> dict[str, int]:
    statuses = db.scalars(select(ImportRow.status).where(ImportRow.batch_id == batch.id))
    batch.summary = summarize(statuses, (batch.summary or {}).get("skipped_blank", 0))
    return batch.summary


def _invalid(field_name: str, message: str) -> AppError:
    return AppError("VALIDATION_ERROR", fields=[FieldError(field=field_name, message=message)])


def load_sheet(db: Session, batch: ImportBatch, sheet_name: str):
    source = db.get(ImportSourceFile, batch.id)
    try:
        workbook = read_workbook(source.content)
    except FileRejected as exc:  # berkas tersimpan sudah lolos saat unggah
        raise _invalid("sheet_name", "Berkas tidak dapat dibaca ulang.") from exc
    try:
        return workbook.sheet(sheet_name)
    except KeyError:
        raise _invalid("sheet_name", "Sheet tidak ada di berkas.") from None


def build_preview(
    db: Session,
    batch: ImportBatch,
    *,
    sheet_name: str,
    header_row: int,
    mapping: dict[str, str],
) -> tuple[int, int]:
    """Bangun atau hitung ulang pratinjau. Tidak commit.

    Kembalikan `(jumlah koreksi usang, jumlah koreksi yang dibatalkan oleh perubahan ini)`.
    """
    sheet = load_sheet(db, batch, sheet_name)
    columns = header_columns(sheet, header_row)
    errors = validate_mapping(mapping, [c["key"] for c in columns])
    if errors:
        raise AppError("VALIDATION_ERROR", fields=errors)
    rows, skipped = data_rows(sheet, header_row)
    if not rows:
        raise _invalid("header_row", "Tidak ada baris data di bawah baris header ini.")

    regions = RegionIndex.from_db(db)
    required = required_fields()
    existing = db.scalars(
        select(ImportRow).where(ImportRow.batch_id == batch.id).order_by(ImportRow.row_number)
    ).all()
    rebuild = not existing or batch.sheet_name != sheet_name or batch.header_row != header_row
    stale_total = cancelled_total = 0
    old_mapping = dict(batch.mapping or {})
    evaluated: list[ImportRow] = []
    if rebuild:
        db.execute(delete(ImportRow).where(ImportRow.batch_id == batch.id))
        for number, cells in rows:
            result = evaluate_row(cells, mapping, regions, required_fields=required)
            row = ImportRow(id=uuid.uuid4(), batch_id=batch.id, row_number=number,
                            source_cells=cells, corrections=[], duplicate_matches=[])
            apply_result(row, result)
            db.add(row)
            evaluated.append(row)
    else:
        for row in existing:
            corrections, stale, cancelled = reconcile_corrections(
                list(row.corrections or []), old_mapping, mapping
            )
            stale_total += stale
            cancelled_total += cancelled
            row.corrections = corrections
            result = evaluate_row(row.source_cells, mapping, regions, required_fields=required,
                                  corrections=corrections, excluded=row.excluded_by is not None)
            apply_result(row, result)
            evaluated.append(row)
    db.flush()
    duplicates.refresh_batch(db, evaluated)

    batch.sheet_name = sheet_name
    batch.header_row = header_row
    batch.header_columns = [{"key": c["key"], "header": c["header"]} for c in columns]
    batch.mapping = dict(mapping)
    batch.synonyms_version = synonyms_version()
    batch.capital_rule_version_id = load_active_rule(db, "NORMALISASI_MODAL").id
    batch.preview_built_at = func.now()
    batch.status = "PRATINJAU"
    batch.summary = summarize((r.status for r in evaluated), skipped)
    db.flush()
    return stale_total, cancelled_total
