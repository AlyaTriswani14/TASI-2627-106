"""Layanan pembacaan, validasi, dan pendaftaran manifest lokal (fitur 003 T103; R14, KT-139).

Manifest dibaca hanya dari `BENCHMARK_MANIFEST_DIRS` (`synthetic`, `benchmark-local`).
Berkas di `benchmark-local/` hanya dibaca saat staf mendaftarkan manifest atau saat run
dijalankan; `list_available_manifests` hanya membaca nama berkas `.json`. Isi record dan
`konteks_penyamaran` tidak pernah disimpan di basis data.
"""

import hashlib
import json
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.benchmark import DevManifest
from app.models.kbli import KbliEntry
from app.models.users import User
from app.models.wilayah import ReferenceVersion
from app.schemas.errors import AppError
from app.services.idempotency import execute_idempotent, request_hash
from app.settings import Settings, get_settings

MANIFEST_REGISTER_OP = "BENCHMARK_MANIFEST_REGISTER"
MAX_MANIFEST_BYTES = 5 * 1024 * 1024
MAX_REPORTED_IDS = 50

SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.json$")
RECORD_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
CODE_5_RE = re.compile(r"^\d{5}$")
CODE_2_RE = re.compile(r"^\d{2}$")

DEV_TOP_KEYS = frozenset({"format", "dataset_label", "split", "description", "records"})
DEV_RECORD_ALLOWED_KEYS = frozenset(
    {
        "record_id",
        "split",
        "jenis_usaha",
        "deskripsi_produk",
        "kecamatan",
        "label_golongan_pokok",
        "label_kelompok",
        "informasi_tidak_memadai",
        "konteks_penyamaran",
    }
)
DEV_RECORD_REQUIRED_KEYS = frozenset({"record_id", "split", "jenis_usaha", "kecamatan"})
TEST_LIST_TOP_KEYS = frozenset({"format", "dataset_label", "record_ids", "description"})

VIOLATION_MESSAGES = {
    "FORMAT_TIDAK_DIKENAL": "Format berkas atau struktur record manifest tidak dikenal.",
    "SPLIT_BUKAN_PENGEMBANGAN": "Terdapat record atau manifest dengan split selain 'pengembangan'.",
    "ID_UJI_TERKUNCI": "Terdapat ID record yang tercantum di daftar ID uji aktif.",
    "ID_GANDA": "Terdapat ID record ganda di dalam manifest.",
    "TEKS_WAJIB_KOSONG": "Terdapat teks wajib (jenis usaha atau kecamatan) yang kosong.",
    "LABEL_TIDAK_SAH": "Terdapat label golongan pokok atau kelompok yang tidak sah terhadap kamus.",
    "BERKAS_TIDAK_ADA": "Berkas manifest tidak ditemukan di direktori yang dipilih.",
    "NAMA_BERKAS_TIDAK_SAH": "Nama berkas atau direktori manifest tidak sah.",
    "SUDAH_TERDAFTAR": "Manifest dengan checksum yang sama sudah terdaftar aktif.",
}


class ManifestValidationError(Exception):
    def __init__(self, violations: list[dict[str, Any]]) -> None:
        super().__init__("; ".join(v["code"] for v in violations))
        self.violations = violations

    def to_app_error(self) -> AppError:
        return AppError("MANIFEST_REJECTED", extra={"violations": self.violations})


@dataclass(frozen=True)
class ValidatedManifest:
    kind: str
    dataset_label: str
    record_count: int
    labels_available: bool | None
    warnings: list[str]
    record_ids: list[str]
    records: list[dict[str, Any]]


def _violation(
    code: str, record_ids: list[str] | None = None, total: int | None = None
) -> dict[str, Any]:
    ids = record_ids or []
    return {
        "code": code,
        "message": VIOLATION_MESSAGES[code],
        "record_ids": ids[:MAX_REPORTED_IDS],
        "total": total if total is not None else len(ids),
    }


def validate_filename(filename: str) -> str:
    if (
        not isinstance(filename, str)
        or not filename
        or ".." in filename
        or "/" in filename
        or "\\" in filename
        or filename == ".json"
        or not SAFE_FILENAME_RE.match(filename)
    ):
        raise ManifestValidationError([_violation("NAMA_BERKAS_TIDAK_SAH", [], 0)])
    return filename


def resolve_manifest_path(directory: str, filename: str, settings: Settings) -> Path:
    validate_filename(filename)
    dirs = settings.manifest_directories()
    if directory not in dirs:
        raise ManifestValidationError([_violation("NAMA_BERKAS_TIDAK_SAH", [], 0)])
    base = dirs[directory].resolve()
    target = (base / filename).resolve()
    if target.parent != base:
        raise ManifestValidationError([_violation("NAMA_BERKAS_TIDAK_SAH", [], 0)])
    if not target.is_file():
        raise ManifestValidationError([_violation("BERKAS_TIDAK_ADA", [], 0)])
    return target


def read_json_file(path: Path) -> tuple[str, Any]:
    if not path.is_file():
        raise ManifestValidationError([_violation("BERKAS_TIDAK_ADA", [], 0)])
    if path.stat().st_size > MAX_MANIFEST_BYTES:
        raise ManifestValidationError([_violation("FORMAT_TIDAK_DIKENAL", [], 0)])
    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ManifestValidationError([_violation("FORMAT_TIDAK_DIKENAL", [], 0)]) from exc
    return sha256, data


def validate_manifest_data(
    data: Any,
    *,
    kind: str,
    major_groups: set[str] | frozenset[str],
    groups: set[str] | frozenset[str],
    active_test_ids: set[str] | frozenset[str] | None = None,
) -> ValidatedManifest:
    if not isinstance(data, dict):
        raise ManifestValidationError([_violation("FORMAT_TIDAK_DIKENAL", [], 0)])

    if kind == "DAFTAR_ID_UJI":
        return _validate_test_id_list(data)
    if kind == "PENGEMBANGAN":
        return _validate_dev_manifest(
            data,
            major_groups=major_groups,
            groups=groups,
            active_test_ids=active_test_ids,
        )
    raise ManifestValidationError([_violation("FORMAT_TIDAK_DIKENAL", [], 0)])


def _validate_test_id_list(data: dict[str, Any]) -> ValidatedManifest:
    unknown = set(data.keys()) - TEST_LIST_TOP_KEYS
    if (
        unknown
        or data.get("format") != "daftar-id-uji-v1"
        or data.get("dataset_label") not in {"SINTETIS", "RESMI"}
        or not isinstance(data.get("record_ids"), list)
        or not data["record_ids"]
    ):
        raise ManifestValidationError([_violation("FORMAT_TIDAK_DIKENAL", [], 0)])

    bad_format: list[str] = []
    seen: set[str] = set()
    dup_ids: list[str] = []
    clean_ids: list[str] = []
    for item in data["record_ids"]:
        if not isinstance(item, str) or not RECORD_ID_RE.match(item):
            bad_format.append(str(item)[:40])
            continue
        if item in seen:
            dup_ids.append(item)
        seen.add(item)
        clean_ids.append(item)

    violations: list[dict[str, Any]] = []
    if bad_format:
        violations.append(_violation("FORMAT_TIDAK_DIKENAL", bad_format))
    if dup_ids:
        violations.append(_violation("ID_GANDA", dup_ids))
    if violations:
        raise ManifestValidationError(violations)

    return ValidatedManifest(
        kind="DAFTAR_ID_UJI",
        dataset_label=str(data["dataset_label"]),
        record_count=len(clean_ids),
        labels_available=None,
        warnings=[],
        record_ids=clean_ids,
        records=[],
    )


def _validate_dev_manifest(
    data: dict[str, Any],
    *,
    major_groups: set[str] | frozenset[str],
    groups: set[str] | frozenset[str],
    active_test_ids: set[str] | frozenset[str] | None,
) -> ValidatedManifest:
    unknown_top = set(data.keys()) - DEV_TOP_KEYS
    if (
        unknown_top
        or data.get("format") != "manifest-pengembangan-v1"
        or data.get("dataset_label") not in {"SINTETIS", "GOLD_STANDARD"}
        or not isinstance(data.get("records"), list)
        or not data["records"]
    ):
        raise ManifestValidationError([_violation("FORMAT_TIDAK_DIKENAL", [], 0)])

    if data.get("split") != "pengembangan":
        raise ManifestValidationError([_violation("SPLIT_BUKAN_PENGEMBANGAN", [], 0)])

    buckets: dict[str, list[str]] = defaultdict(list)
    seen_ids: set[str] = set()
    record_ids: list[str] = []
    clean_records: list[dict[str, Any]] = []
    all_have_label_or_insufficient = True

    for idx, rec in enumerate(data["records"]):
        if not isinstance(rec, dict):
            buckets["FORMAT_TIDAK_DIKENAL"].append(f"#{idx + 1}")
            continue

        raw_id = rec.get("record_id")
        rid = raw_id if isinstance(raw_id, str) and RECORD_ID_RE.match(raw_id) else f"#{idx + 1}"

        extra_keys = set(rec.keys()) - DEV_RECORD_ALLOWED_KEYS
        missing_keys = DEV_RECORD_REQUIRED_KEYS - set(rec.keys())
        if (
            extra_keys
            or missing_keys
            or not isinstance(raw_id, str)
            or not RECORD_ID_RE.match(raw_id)
        ):
            buckets["FORMAT_TIDAK_DIKENAL"].append(rid)

        if isinstance(raw_id, str) and RECORD_ID_RE.match(raw_id):
            if raw_id in seen_ids:
                buckets["ID_GANDA"].append(raw_id)
            seen_ids.add(raw_id)
            record_ids.append(raw_id)
            if active_test_ids and raw_id in active_test_ids:
                buckets["ID_UJI_TERKUNCI"].append(raw_id)

        if rec.get("split") != "pengembangan":
            buckets["SPLIT_BUKAN_PENGEMBANGAN"].append(rid)

        jt = rec.get("jenis_usaha")
        kc = rec.get("kecamatan")
        dp = rec.get("deskripsi_produk")
        if (
            not isinstance(jt, str)
            or not jt.strip()
            or not isinstance(kc, str)
            or not kc.strip()
            or (dp is not None and not isinstance(dp, str))
        ):
            buckets["TEKS_WAJIB_KOSONG"].append(rid)

        insufficient = rec.get("informasi_tidak_memadai", False)
        if not isinstance(insufficient, bool):
            buckets["FORMAT_TIDAK_DIKENAL"].append(rid)
            insufficient = False

        konteks = rec.get("konteks_penyamaran")
        if konteks is not None and not isinstance(konteks, dict):
            buckets["FORMAT_TIDAK_DIKENAL"].append(rid)

        lbl_major = rec.get("label_golongan_pokok")
        lbl_group = rec.get("label_kelompok")
        label_bad = False
        if lbl_major is not None:
            if (
                not isinstance(lbl_major, str)
                or not CODE_2_RE.match(lbl_major)
                or lbl_major not in major_groups
            ):
                label_bad = True
        if lbl_group is not None:
            if (
                not isinstance(lbl_group, str)
                or not CODE_5_RE.match(lbl_group)
                or lbl_group not in groups
                or not isinstance(lbl_major, str)
                or not lbl_group.startswith(lbl_major)
            ):
                label_bad = True
        if label_bad:
            buckets["LABEL_TIDAK_SAH"].append(rid)

        if lbl_major is None and not insufficient:
            all_have_label_or_insufficient = False

        clean_records.append(rec)

    if buckets:
        order = (
            "FORMAT_TIDAK_DIKENAL",
            "SPLIT_BUKAN_PENGEMBANGAN",
            "ID_UJI_TERKUNCI",
            "ID_GANDA",
            "TEKS_WAJIB_KOSONG",
            "LABEL_TIDAK_SAH",
        )
        violations = [_violation(code, buckets[code]) for code in order if buckets.get(code)]
        raise ManifestValidationError(violations)

    warnings: list[str] = []
    if len(clean_records) != 100:
        warnings.append("JUMLAH_MANIFEST_BUKAN_100")
    if active_test_ids is None:
        warnings.append("DAFTAR_ID_UJI_BELUM_ADA")

    return ValidatedManifest(
        kind="PENGEMBANGAN",
        dataset_label=str(data["dataset_label"]),
        record_count=len(clean_records),
        labels_available=all_have_label_or_insufficient,
        warnings=warnings,
        record_ids=record_ids,
        records=clean_records,
    )


def _kbli_code_sets(session: Session) -> tuple[set[str], set[str]]:
    version_id = session.scalar(
        select(ReferenceVersion.id).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )
    if version_id is None:
        raise AppError("KBLI_NOT_LOADED")
    rows = session.execute(
        select(KbliEntry.level, KbliEntry.code).where(
            KbliEntry.version_id == version_id,
            KbliEntry.level.in_(("GOLONGAN_POKOK", "KELOMPOK")),
        )
    ).all()
    majors = {code for lvl, code in rows if lvl == "GOLONGAN_POKOK"}
    groups = {code for lvl, code in rows if lvl == "KELOMPOK"}
    return majors, groups


def active_test_id_list_row(session: Session) -> DevManifest | None:
    return session.scalar(
        select(DevManifest).where(
            DevManifest.kind == "DAFTAR_ID_UJI", DevManifest.is_active.is_(True)
        )
    )


def load_active_test_ids(
    session: Session, settings: Settings | None = None
) -> tuple[DevManifest | None, set[str] | None]:
    settings = settings or get_settings()
    row = active_test_id_list_row(session)
    if row is None:
        return None, None
    path = resolve_manifest_path(row.directory_key, row.filename, settings)
    sha, data = read_json_file(path)
    if sha != row.sha256:
        return row, None
    validated = validate_manifest_data(
        data,
        kind="DAFTAR_ID_UJI",
        major_groups=set(),
        groups=set(),
    )
    return row, set(validated.record_ids)


def list_available_manifests(
    session: Session, settings: Settings | None = None
) -> list[dict[str, Any]]:
    """Daftar nama berkas `.json` dari `BENCHMARK_MANIFEST_DIRS` tanpa membaca isinya."""
    settings = settings or get_settings()
    registered_pairs = set(
        session.execute(
            select(DevManifest.directory_key, DevManifest.filename).where(
                DevManifest.is_active.is_(True)
            )
        ).all()
    )
    items: list[dict[str, Any]] = []
    for dir_key, dir_path in settings.manifest_directories().items():
        if not dir_path.is_dir():
            continue
        files = sorted(
            p.name
            for p in dir_path.iterdir()
            if p.is_file() and SAFE_FILENAME_RE.match(p.name) and p.name != ".json"
        )
        for name in files:
            items.append(
                {
                    "directory": dir_key,
                    "filename": name,
                    "registered": (dir_key, name) in registered_pairs,
                }
            )
    return items


def register_manifest(
    session: Session,
    user: User,
    *,
    directory: str,
    filename: str,
    kind: str,
    idempotency_key: uuid.UUID,
    settings: Settings | None = None,
) -> DevManifest:
    settings = settings or get_settings()
    digest = request_hash({"directory": directory, "filename": filename, "kind": kind})

    def _action() -> DevManifest:
        path = resolve_manifest_path(directory, filename, settings)
        sha256, data = read_json_file(path)
        existing = session.scalar(
            select(DevManifest).where(
                DevManifest.kind == kind,
                DevManifest.directory_key == directory,
                DevManifest.filename == filename,
                DevManifest.sha256 == sha256,
                DevManifest.is_active.is_(True),
            )
        )
        if existing is not None:
            raise ManifestValidationError([_violation("SUDAH_TERDAFTAR", [], 0)])

        majors: set[str] = set()
        groups: set[str] = set()
        active_test_ids: set[str] | None = None
        if kind == "PENGEMBANGAN":
            majors, groups = _kbli_code_sets(session)
            _, active_test_ids = load_active_test_ids(session, settings)

        validated = validate_manifest_data(
            data,
            kind=kind,
            major_groups=majors,
            groups=groups,
            active_test_ids=active_test_ids,
        )

        if kind == "DAFTAR_ID_UJI":
            session.execute(
                update(DevManifest)
                .where(DevManifest.kind == "DAFTAR_ID_UJI", DevManifest.is_active.is_(True))
                .values(is_active=False)
            )
            session.flush()

        row = DevManifest(
            id=uuid.uuid4(),
            kind=kind,
            filename=filename,
            directory_key=directory,
            sha256=sha256,
            record_count=validated.record_count,
            dataset_label=validated.dataset_label,
            labels_available=validated.labels_available,
            warnings=validated.warnings,
            registered_by=user.id,
            is_active=True,
        )
        session.add(row)
        session.flush()
        return row

    try:
        manifest_id, _ = execute_idempotent(
            session,
            user_id=user.id,
            key=idempotency_key,
            operation=MANIFEST_REGISTER_OP,
            digest=digest,
            response_status=201,
            action=_action,
        )
    except ManifestValidationError as exc:
        session.rollback()
        raise exc.to_app_error() from exc

    row = session.get(DevManifest, manifest_id)
    assert row is not None
    return row


@dataclass(frozen=True)
class ManifestReadResult:
    checksum_matched: bool
    has_test_overlap_or_invalid_split: bool
    records: list[dict[str, Any]]
    sha256: str


def read_manifest_for_run(
    session: Session,
    dev_manifest: DevManifest,
    *,
    major_groups: set[str] | frozenset[str],
    groups: set[str] | frozenset[str],
    active_test_ids: set[str] | frozenset[str] | None,
    settings: Settings | None = None,
) -> ManifestReadResult:
    """Baca ulang berkas manifest dari folder lokal saat run dibuat/diproses dan cek integritas."""
    settings = settings or get_settings()
    try:
        path = resolve_manifest_path(dev_manifest.directory_key, dev_manifest.filename, settings)
        sha256, data = read_json_file(path)
    except ManifestValidationError:
        return ManifestReadResult(False, False, [], "")

    if sha256 != dev_manifest.sha256:
        return ManifestReadResult(False, False, [], sha256)

    try:
        validated = validate_manifest_data(
            data,
            kind=dev_manifest.kind,
            major_groups=major_groups,
            groups=groups,
            active_test_ids=active_test_ids,
        )
    except ManifestValidationError as exc:
        codes = {v["code"] for v in exc.violations}
        has_split_or_id = bool(codes & {"SPLIT_BUKAN_PENGEMBANGAN", "ID_UJI_TERKUNCI", "ID_GANDA"})
        return ManifestReadResult(True, has_split_or_id or True, [], sha256)

    return ManifestReadResult(True, False, validated.records, sha256)
