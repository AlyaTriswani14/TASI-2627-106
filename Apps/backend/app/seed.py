"""Seed sintetis fitur 001: `uv run python -m app.seed [--reset]` (research R21, KT-23, KT-27).

- ID deterministik (UUIDv5 dari kunci tetap) sehingga pemuatan ulang menghasilkan ID yang sama.
- Kata sandi keempat akun diambil dari SEED_DEMO_PASSWORD (Apps/.env), di-hash Argon2id.
- `--reset` mengosongkan data usaha, draf, dan sesi, lalu memuat ulang wilayah, akun, dan usaha.
- Setiap usaha: revisi 1 + satu audit BUSINESS_CREATED beraktor sistem (data awal sintetis),
  alasan DATA_AWAL_SINTETIS, `changes` dari builder allowlist yang sama dengan audit pengguna.
- Fitur 002 (T025): kunci identitas (`business_type_key`, `owner_name_key`) diisi; `--reset` juga
  mengosongkan tabel impor dan riwayat penandaan duplikat, tetapi tidak `rule_versions`.
- Fitur 002 (T088): skala per kriteria dihitung dari aturan `SKALA_USAHA` aktif dan ikut snapshot
  revisi 1.
- Fitur 003 (T031): `--reset` juga mengosongkan manifest pengembangan, run benchmark, hasil per
  record, dan log pemanggilan model (TRUNCATE tidak memicu trigger append-only 0008). Tiga aturan
  dinas `menunggu-dokumen-dinas` (`rule_versions`) tetap. Kamus KBLI, catatan pencocokan PDF oleh
  manusia, dan indeks retrieval tidak dikosongkan: ingest dan build index idempoten per checksum
  (Fase 3 dan Fase 5), dan catatan pencocokan PDF adalah jejak pemeriksaan manusia.
- Fitur 003 (T045): seed memuat kamus resmi `Apps/data/reference/Kamus_KBLI_2025.xlsx` lewat ingest
  yang sama dengan perintah internal (pelaku alat internal, `loaded_by` null). Checksum yang sudah
  dimuat dilewati tanpa penulisan, sehingga seed kedua tidak membuat versi baru.
- Fitur 003 (T084): setelah ingest, seed membangun indeks BM25 dan embedding simulasi
  `simulasi-hash-v1` untuk versi kamus aktif (`build_indexes`, idempoten per checksum: seed kedua
  memakai baris indeks yang sama).
"""

import argparse
import json
import sys
import uuid
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.password import hash_password
from app.db import new_session
from app.models.businesses import Business
from app.models.identity import BusinessIdentity
from app.models.revisions import BusinessRevision
from app.models.users import User
from app.models.wilayah import District, ReferenceVersion, Village
from app.services.audit import build_changes, record_event
from app.services.businesses import snapshot
from app.services.duplicates import normalize_name
from app.services.quality.identity_keys import identity_key
from app.services.quality.rules import load_active_rule
from app.services.quality.scale import scale_columns
from app.services.standardization import build_indexes, kbli_ingest
from app.settings import get_settings

SEED_FILE = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "seed_001.json"
NAMESPACE = uuid.UUID("5d0b6f1e-0001-4c3a-9a51-7e1d2c000001")  # tetap; jangan diubah

# Data usaha yang dikosongkan oleh --reset (TRUNCATE tidak memicu trigger append-only).
RESET_TABLES = (
    "model_calls",
    "benchmark_record_results",
    "benchmark_runs",
    "dev_manifests",
    "duplicate_staff_markings",
    "audit_events",
    "business_revisions",
    "duplicate_reviews",
    "idempotency_keys",
    "form_drafts",
    "business_identity",
    "businesses",
    "import_rows",
    "import_source_files",
    "import_batches",
    "user_sessions",
)
BUSINESS_FIELDS = (
    "district_code", "village_code", "business_name", "business_type_raw",
    "main_product_description", "years_operating", "capital_idr", "has_nib", "nib", "has_pirt",
    "has_halal",
)
IDENTITY_FIELDS = ("owner_name", "nik", "phone", "address")


class SeedError(Exception):
    """Seed tidak dapat dijalankan; pesan berbahasa Indonesia untuk pengguna."""


def _id(key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, key)


def load_seed_data(path: Path = SEED_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def seed(session: Session, password: str, *, reset: bool, data: dict | None = None) -> dict:
    """Muat data awal sintetis ke sesi (commit oleh pemanggil). Mengembalikan ringkasan jumlah."""
    if not password:
        raise SeedError("SEED_DEMO_PASSWORD kosong. Isi nilainya di Apps/.env lalu ulangi.")
    data = data or load_seed_data()

    if reset:
        session.execute(text(f"TRUNCATE {', '.join(RESET_TABLES)} RESTART IDENTITY CASCADE"))
    elif session.scalar(select(func.count()).select_from(Business)):
        raise SeedError("Data usaha sudah ada. Jalankan dengan --reset untuk memuat ulang.")

    region = data["region_reference"]
    version_id = _id(region["key"])
    session.merge(
        ReferenceVersion(
            id=version_id,
            kind=region["kind"],
            version_label=region["version_label"],
            source=region["source"],
            is_example=region["is_example"],
            is_active=True,
        )
    )
    session.flush()
    for d in data["districts"]:
        session.merge(District(code=d["code"], name=d["name"], reference_version_id=version_id))
    session.flush()
    for v in data["villages"]:
        session.merge(
            Village(code=v["code"], district_code=v["district_code"], name=v["name"],
                    reference_version_id=version_id)
        )
    session.flush()

    password_hash = hash_password(password)
    for u in data["users"]:
        session.merge(
            User(
                id=_id(f"user:{u['username']}"),
                username=u["username"],
                display_name=u["display_name"],
                password_hash=password_hash,
                role=u["role"],
                village_code=u["village_code"],
                is_active=True,
            )
        )
    session.flush()

    scale_rule = load_active_rule(session, "SKALA_USAHA")
    for item in data["businesses"]:
        business = Business(
            id=_id(item["key"]),
            **{f: item[f] for f in BUSINESS_FIELDS},
            # Seed tidak memuat kisaran penjualan: skala menurut penjualan `KISARAN_KOSONG`.
            **scale_columns(item["capital_idr"], item.get("annual_sales_band"), scale_rule,
                            computed_at=func.now()),
            business_name_norm=normalize_name(item["business_name"]),
            business_type_key=identity_key(item["business_type_raw"]),
            data_origin="DATA_AWAL_SINTETIS",
            operational_status="AKTIF",
            revision=1,
            created_by=None,  # aktor sistem, bukan akun operator (KT-27)
        )
        session.add(business)
        session.flush()
        identity = BusinessIdentity(
            business_id=business.id,
            **{f: item[f] for f in IDENTITY_FIELDS},
            owner_name_norm=normalize_name(item["owner_name"]),
            owner_name_key=identity_key(item["owner_name"]),
        )
        session.add(identity)
        session.flush()
        session.refresh(business)

        business_snap = snapshot(business)
        identity_snap = snapshot(identity)
        session.add(
            BusinessRevision(
                business_id=business.id,
                revision=1,
                business_snapshot=business_snap,
                identity_snapshot=identity_snap,
                created_by=None,
            )
        )
        record_event(
            session,
            business_id=business.id,
            action="BUSINESS_CREATED",
            actor_kind="SISTEM_DATA_AWAL",
            actor_user_id=None,
            revision_before=None,
            revision_after=1,
            changes=build_changes(None, {**business_snap, **identity_snap}),
            reason="DATA_AWAL_SINTETIS",
        )
    session.flush()

    # Fitur 003 (T045): kamus KBLI resmi, idempoten per SHA-256 (alat internal, tanpa --actor).
    kbli = kbli_ingest.ingest_file(session, kbli_ingest.OFFICIAL_FILE)
    # Fitur 003 (T084): indeks retrieval untuk versi aktif, idempoten per checksum.
    indexes = build_indexes.build_indexes(session)
    return {
        "indeks": indexes,
        "desa": len(data["villages"]),
        "akun": len(data["users"]),
        "usaha": len(data["businesses"]),
        "kbli": kbli,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Memuat data awal sintetis fitur 001.")
    parser.add_argument("--reset", action="store_true",
                        help="kosongkan data usaha, draf, dan sesi lalu muat ulang")
    args = parser.parse_args(argv)

    password = get_settings().SEED_DEMO_PASSWORD
    if not password:
        print("Gagal: SEED_DEMO_PASSWORD kosong. Isi nilainya di Apps/.env lalu ulangi.",
              file=sys.stderr)
        sys.exit(1)

    session = new_session()
    try:
        summary = seed(session, password, reset=args.reset)
        session.commit()
    except (SeedError, kbli_ingest.KbliIngestError, build_indexes.BuildIndexError) as exc:
        session.rollback()
        print(f"Gagal: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        session.close()
    print(
        f"Seed sintetis dimuat: {summary['desa']} desa, {summary['akun']} akun, "
        f"{summary['usaha']} usaha (data awal sintetis)."
    )
    kbli = summary["kbli"]
    state = "dimuat" if kbli.status == "DIMUAT" else "sudah dimuat sebelumnya"
    print(
        f"Kamus KBLI 2025 {state}: versi {kbli.version_id}, "
        f"{kbli_ingest.format_counts(kbli.entry_counts)}."
    )
    for line in build_indexes.describe(summary["indeks"]):
        print(line)


if __name__ == "__main__":
    main()
