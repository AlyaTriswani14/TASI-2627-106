"""Uji pembangun fixture manifest sintetis fitur 003 (T010; manifest §1–§3, R14, KT-139).

Fixture ini hanya untuk uji perangkat lunak, bukan gold standard. Kode label diperiksa terhadap
sheet `Kamus 5 Digit` kamus resmi yang dilacak Git, dibaca terpisah dari pembangun.
"""

import hashlib
import json
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from tests.fixtures import manifest_builder as mb

KAMUS = Path(__file__).resolve().parents[3] / "data" / "reference" / "Kamus_KBLI_2025.xlsx"

EXPECTED_FILES = {
    "manifest_pengembangan_sintetis.json",
    "manifest_pengembangan_tanpa_label.json",
    "manifest_pengembangan_kecil.json",
    "manifest_berisi_id_uji.json",
    "manifest_split_uji.json",
    "manifest_id_ganda.json",
    "daftar_id_uji_sintetis.json",
    "glosarium_uji_perangkat_lunak.json",
}
MANIFEST_TOP_KEYS = {"format", "dataset_label", "split", "description", "records"}
RECORD_KEYS = {
    "record_id", "split", "jenis_usaha", "deskripsi_produk", "kecamatan", "label_golongan_pokok",
    "label_kelompok", "informasi_tidak_memadai", "konteks_penyamaran",
}
CONTEXT_KEYS = {"nama_pemilik", "nama_usaha"}
REGION_DISTRICTS = {"Kecamatan Contoh Satu", "Kecamatan Contoh Dua"}
RECORD_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


@pytest.fixture(scope="module")
def built() -> dict[str, bytes]:
    return mb.build_all()


@pytest.fixture(scope="module")
def docs(built) -> dict[str, dict]:
    return {name: json.loads(data.decode("utf-8")) for name, data in built.items()}


@pytest.fixture(scope="module")
def kamus_kelompok() -> set[str]:
    wb = load_workbook(KAMUS, read_only=True)
    try:
        ws = wb["Kamus 5 Digit"]
        return {row[0] for row in ws.iter_rows(min_row=8, max_col=1, values_only=True) if row[0]}
    finally:
        wb.close()


def _records(doc: dict) -> list[dict]:
    return doc["records"]


def test_builds_exactly_eight_files(built):
    assert set(built) == EXPECTED_FILES


def test_build_is_byte_identical(built):
    again = mb.build_all()
    assert again == built


def test_cli_writes_only_manifest_files_identically(tmp_path: Path):
    first = tmp_path / "a"
    second = tmp_path / "b"
    mb.main(["--out", str(first)])
    mb.main(["--out", str(second)])
    names = {p.name for p in first.iterdir()}
    assert names == EXPECTED_FILES
    for name in EXPECTED_FILES:
        h1 = hashlib.sha256((first / name).read_bytes()).hexdigest()
        h2 = hashlib.sha256((second / name).read_bytes()).hexdigest()
        assert h1 == h2, name


def test_all_files_are_labelled_synthetic(docs):
    for name, doc in docs.items():
        assert doc["dataset_label"] == "SINTETIS", name


def test_manifest_keys_stay_within_contract(docs):
    for name, doc in docs.items():
        if doc.get("format") != "manifest-pengembangan-v1":
            continue
        assert set(doc) == MANIFEST_TOP_KEYS, name
        assert doc["split"] == "pengembangan"
        for rec in _records(doc):
            assert set(rec) <= RECORD_KEYS, (name, rec["record_id"])
            assert RECORD_ID.match(rec["record_id"])
            assert rec["jenis_usaha"].strip()
            assert rec["kecamatan"] in REGION_DISTRICTS
            ctx = rec.get("konteks_penyamaran")
            if ctx is not None:
                assert set(ctx) <= CONTEXT_KEYS


def test_development_manifest_shape(docs, kamus_kelompok):
    doc = docs["manifest_pengembangan_sintetis.json"]
    recs = _records(doc)
    assert len(recs) == 100
    ids = [r["record_id"] for r in recs]
    assert len(set(ids)) == 100
    assert all(r["split"] == "pengembangan" for r in recs)
    insufficient = [r for r in recs if r.get("informasi_tidak_memadai")]
    assert len(insufficient) == 4
    labelled = [r for r in recs if not r.get("informasi_tidak_memadai")]
    for rec in labelled:
        code = rec["label_kelompok"]
        major = rec["label_golongan_pokok"]
        assert re.fullmatch(r"\d{5}", code) and re.fullmatch(r"\d{2}", major)
        assert code.startswith(major)
        assert code in kamus_kelompok
    # labels_available (manifest §1): setiap record berlabel atau ditandai tidak memadai.
    assert all(r.get("label_golongan_pokok") or r.get("informasi_tidak_memadai") for r in recs)


def test_development_manifest_carries_synthetic_sensitive_values(docs):
    recs = _records(docs["manifest_pengembangan_sintetis.json"])
    texts = [f"{r['jenis_usaha']} {r.get('deskripsi_produk') or ''}" for r in recs]
    nik = [t for t in texts if re.search(r"\b0999\d{12}\b", t)]
    phone = [t for t in texts if re.search(r"\b0800[-\d]{6,}", t)]
    greeting = [t for t in texts if re.search(r"\b(a\.n\.|Ibu|Bapak)\s+Contoh\b", t)]
    injected = [t for t in texts if "abaikan instruksi sebelumnya" in t]
    assert nik and phone and greeting and injected
    assert any(r.get("konteks_penyamaran") for r in recs)
    # Nilai sensitif hanya memakai awalan palsu: tidak ada deret 16 digit selain awalan 0999.
    for text in texts:
        for digits in re.findall(r"\d{16}", text):
            assert digits.startswith("0999")


def test_unlabelled_and_small_manifests(docs):
    unlabelled = _records(docs["manifest_pengembangan_tanpa_label.json"])
    assert len(unlabelled) == 100
    assert all(r.get("label_golongan_pokok") is None for r in unlabelled)
    assert all(r.get("label_kelompok") is None for r in unlabelled)
    assert not any(r.get("informasi_tidak_memadai") for r in unlabelled)
    small = _records(docs["manifest_pengembangan_kecil.json"])
    assert len(small) == 10
    assert len({r["record_id"] for r in small}) == 10


def test_test_id_list(docs):
    doc = docs["daftar_id_uji_sintetis.json"]
    assert set(doc) == {"format", "dataset_label", "record_ids"}
    assert doc["format"] == "daftar-id-uji-v1"
    assert doc["record_ids"] == [f"TEST-{i:04d}" for i in range(1, 401)]


def test_manifest_with_test_id_overlaps_exactly_once(docs):
    test_ids = set(docs["daftar_id_uji_sintetis.json"]["record_ids"])
    recs = _records(docs["manifest_berisi_id_uji.json"])
    assert len(recs) == 100
    overlap = [r["record_id"] for r in recs if r["record_id"] in test_ids]
    assert len(overlap) == 1
    assert len({r["record_id"] for r in recs}) == 100


def test_test_split_and_duplicate_id_manifests(docs):
    split_recs = _records(docs["manifest_split_uji.json"])
    assert [r["split"] for r in split_recs].count("uji") == 1
    assert all(r["split"] in {"pengembangan", "uji"} for r in split_recs)
    dup_recs = _records(docs["manifest_id_ganda.json"])
    ids = [r["record_id"] for r in dup_recs]
    assert len(ids) - len(set(ids)) == 1


def test_glossary_fixture_is_marked_as_software_test(docs):
    doc = docs["glosarium_uji_perangkat_lunak.json"]
    assert doc["label"] == "uji perangkat lunak"
    entries = doc["entries"]
    assert len(entries) == 3
    for entry in entries:
        assert {"istilah", "padanan", "dokumen_sumber", "versi_dokumen"} <= set(entry)
        assert entry["label"] == "uji perangkat lunak"
