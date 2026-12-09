"""Kandidat duplikat pada impor (R10, FR-017; data-model 002 §4; T069).

Aturan: kandidat bila desa sama dan (a) NIK sama atau (b) kunci nama pengusaha dan kunci jenis usaha
sama dan keduanya tidak kosong (`identity_key`, R10). Pemeriksaan mencakup baris lain dalam batch
(setelah wilayah dan koreksi diterapkan) dan usaha yang sudah ada. Baris dikecualikan tidak ikut,
baik sebagai baris yang diperiksa maupun sebagai pasangan. Dalam satu berkas, hanya baris yang lebih
bawah yang ditandai dan merujuk baris yang lebih atas (data-model §7). Tidak ada penggabungan atau
penghapusan: hasilnya hanya `import_rows.duplicate_matches` dan temuan `DUPLIKAT_*`.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.imports import ImportRow
from app.services.quality.findings import make_finding, row_status
from app.services.quality.identity_keys import identity_key

FIELD = "duplicate"
UNDECIDED = "DUPLIKAT_BELUM_DIPUTUSKAN"
CONTINUED = "DUPLIKAT_DIIMPOR_TERPISAH"


@dataclass(frozen=True)
class RowKeys:
    row_number: int
    village_code: str | None
    nik: str | None
    owner_key: str | None
    type_key: str | None
    excluded: bool


@dataclass(frozen=True)
class ExistingBusiness:
    id: str
    village_code: str
    nik: str | None
    owner_key: str | None
    type_key: str | None


def row_keys(row_number: int, result, *, excluded: bool) -> RowKeys:
    """Kunci identitas baris dari nilai terpetakan (`RowResult` atau baris tersimpan)."""
    values = result.mapped_values or {}
    return RowKeys(
        row_number=row_number,
        village_code=result.village_code,
        nik=values.get("nik"),
        owner_key=identity_key(values.get("owner_name")),
        type_key=identity_key(values.get("business_type_raw")),
        excluded=excluded,
    )


def _reasons(a, b) -> list[str]:
    reasons = []
    if a.nik and a.nik == b.nik:
        reasons.append("NIK_SAMA")
    if a.owner_key and a.type_key and (a.owner_key, a.type_key) == (b.owner_key, b.type_key):
        reasons.append("NAMA_JENIS_SAMA")
    return reasons


def find_matches(
    rows: Sequence[RowKeys], existing: Sequence[ExistingBusiness]
) -> dict[int, list[dict]]:
    """`{nomor baris: [{"kind": "BARIS"|"USAHA", "ref", "reasons"}]}`; tanpa kandidat = absen."""
    by_village: dict[str, list[ExistingBusiness]] = {}
    for business in existing:
        by_village.setdefault(business.village_code, []).append(business)
    # Indeks baris lebih atas per kunci agar pemeriksaan 5.000 baris tetap linear.
    by_nik: dict[tuple[str, str], list[RowKeys]] = {}
    by_name: dict[tuple[str, str, str], list[RowKeys]] = {}
    matches: dict[int, list[dict]] = {}
    for row in sorted(rows, key=lambda r: r.row_number):
        if row.excluded or row.village_code is None:
            continue
        found: list[dict] = []
        uppers: dict[int, RowKeys] = {}
        if row.nik:
            uppers.update((r.row_number, r) for r in by_nik.get((row.village_code, row.nik), []))
        if row.owner_key and row.type_key:
            name_key = (row.village_code, row.owner_key, row.type_key)
            uppers.update((r.row_number, r) for r in by_name.get(name_key, []))
        for number in sorted(uppers):
            found.append({"kind": "BARIS", "ref": number, "reasons": _reasons(row, uppers[number])})
        for business in by_village.get(row.village_code, []):
            reasons = _reasons(row, business)
            if reasons:
                found.append({"kind": "USAHA", "ref": business.id, "reasons": reasons})
        if found:
            matches[row.row_number] = found
        if row.nik:
            by_nik.setdefault((row.village_code, row.nik), []).append(row)
        if row.owner_key and row.type_key:
            by_name.setdefault((row.village_code, row.owner_key, row.type_key), []).append(row)
    return matches


def with_duplicates(result, matches: list[dict], decision: str | None, *, excluded: bool):
    """Tambahkan temuan duplikat (MASALAH sampai diputuskan) dan hitung ulang status baris."""
    findings = [f for f in result.findings if f["field"] != FIELD]
    if matches and not excluded:
        code = CONTINUED if decision == "IMPOR_TERPISAH" else UNDECIDED
        findings.append(make_finding(FIELD, code))
    return replace(result, findings=findings, status=row_status(findings, excluded=excluded))


# --- Basis data ---------------------------------------------------------------------------------


def existing_businesses(db: Session, villages: Iterable[str]) -> list[ExistingBusiness]:
    """Usaha yang ada di desa-desa baris (kunci identitas tersimpan, R10)."""
    wanted = {v for v in villages if v}
    if not wanted:
        return []
    rows = db.execute(
        select(Business.id, Business.village_code, BusinessIdentity.nik,
               BusinessIdentity.owner_name_key, Business.business_type_key)
        .join(BusinessIdentity, BusinessIdentity.business_id == Business.id)
        .where(Business.village_code.in_(wanted))
    ).all()
    return [ExistingBusiness(id=str(r[0]), village_code=r[1], nik=r[2], owner_key=r[3],
                             type_key=r[4]) for r in rows]


@dataclass
class _Stored:
    """Adaptor baris tersimpan untuk `row_keys`/`with_duplicates`."""

    mapped_values: dict
    village_code: str | None
    findings: list
    status: str


def batch_matches(db: Session, rows: Sequence[ImportRow]) -> dict[int, list[dict]]:
    keys = [
        row_keys(r.row_number, r, excluded=r.excluded_by is not None) for r in rows
    ]
    existing = existing_businesses(db, (k.village_code for k in keys if not k.excluded))
    return find_matches(keys, existing)


def refresh_batch(db: Session, rows: Sequence[ImportRow]) -> None:
    """Hitung ulang kandidat seluruh baris batch dari nilai tersimpan; tulis temuan dan status."""
    matches = batch_matches(db, rows)
    for row in rows:
        excluded = row.excluded_by is not None
        found = matches.get(row.row_number, [])
        stored = _Stored(row.mapped_values or {}, row.village_code, list(row.findings or []),
                         row.status)
        updated = with_duplicates(stored, found, row.duplicate_decision, excluded=excluded)
        row.duplicate_matches = found
        row.findings = updated.findings
        row.status = updated.status


def new_candidate_rows(db: Session, rows: Sequence[ImportRow]) -> list[int]:
    """Untuk konfirmasi: baris yang kini punya kandidat usaha yang belum tercatat di pratinjau."""
    matches = batch_matches(db, rows)
    changed = []
    for row in rows:
        if row.excluded_by is not None:
            continue
        known = {(m["kind"], str(m["ref"])) for m in row.duplicate_matches or []}
        now = {(m["kind"], str(m["ref"])) for m in matches.get(row.row_number, [])}
        if now - known:
            changed.append(row.row_number)
    return changed


def candidate_business_id(match: dict, businesses_by_row: dict[int, uuid.UUID]) -> uuid.UUID:
    if match["kind"] == "BARIS":
        return businesses_by_row[int(match["ref"])]
    return uuid.UUID(match["ref"])
