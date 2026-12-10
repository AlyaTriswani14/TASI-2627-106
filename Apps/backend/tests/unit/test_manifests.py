"""Uji unit validasi manifest lokal (fitur 003 T086; manifest §1–§2, R14, FR-029, FR-045)."""

import json

import pytest

from app.services.standardization import manifests
from tests.fixtures import manifest_builder as builder

MAJOR_GROUPS = {"01", "10", "47"}
GROUPS = {"01111", "10794", "47111"}


def _valid_dev_doc(*, count: int = 100) -> dict:
    records = [
        {
            "record_id": f"DEV-{i:04d}",
            "split": "pengembangan",
            "jenis_usaha": "jual keripik pisang",
            "deskripsi_produk": "kemasan 250 g",
            "kecamatan": "Kecamatan Contoh Satu",
            "label_golongan_pokok": "10",
            "label_kelompok": "10794",
            "informasi_tidak_memadai": False,
        }
        for i in range(1, count + 1)
    ]
    return {
        "format": "manifest-pengembangan-v1",
        "dataset_label": "SINTETIS",
        "split": "pengembangan",
        "description": "Manifest uji",
        "records": records,
    }


def _codes(exc_info) -> list[str]:
    return [v["code"] for v in exc_info.value.violations]


def test_valid_pengembangan_manifest_passes() -> None:
    doc = _valid_dev_doc(count=100)
    res = manifests.validate_manifest_data(
        doc,
        kind="PENGEMBANGAN",
        major_groups=MAJOR_GROUPS,
        groups=GROUPS,
        active_test_ids={"TEST-0001"},
    )
    assert res.dataset_label == "SINTETIS"
    assert res.record_count == 100
    assert res.labels_available is True
    assert res.warnings == []


def test_valid_daftar_id_uji_passes() -> None:
    doc = {
        "format": "daftar-id-uji-v1",
        "dataset_label": "RESMI",
        "record_ids": [f"TEST-{i:04d}" for i in range(1, 5)],
    }
    res = manifests.validate_manifest_data(
        doc,
        kind="DAFTAR_ID_UJI",
        major_groups=MAJOR_GROUPS,
        groups=GROUPS,
    )
    assert res.dataset_label == "RESMI"
    assert res.record_count == 4
    assert res.labels_available is None
    assert res.warnings == []


@pytest.mark.parametrize("bad_key", ["nik", "nama", "alamat", "telepon"])
def test_identity_keys_rejected_as_format_tidak_dikenal(bad_key: str) -> None:
    doc = _valid_dev_doc(count=2)
    doc["records"][0][bad_key] = "nilai"
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_manifest_data(
            doc,
            kind="PENGEMBANGAN",
            major_groups=MAJOR_GROUPS,
            groups=GROUPS,
        )
    assert "FORMAT_TIDAK_DIKENAL" in _codes(exc)


def test_split_not_pengembangan_rejected() -> None:
    doc = _valid_dev_doc(count=3)
    doc["records"][1]["split"] = "uji"
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_manifest_data(
            doc,
            kind="PENGEMBANGAN",
            major_groups=MAJOR_GROUPS,
            groups=GROUPS,
        )
    assert "SPLIT_BUKAN_PENGEMBANGAN" in _codes(exc)
    viol = next(v for v in exc.value.violations if v["code"] == "SPLIT_BUKAN_PENGEMBANGAN")
    assert viol["record_ids"] == ["DEV-0002"]


def test_duplicate_record_ids_rejected() -> None:
    doc = _valid_dev_doc(count=3)
    doc["records"][2]["record_id"] = "DEV-0001"
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_manifest_data(
            doc,
            kind="PENGEMBANGAN",
            major_groups=MAJOR_GROUPS,
            groups=GROUPS,
        )
    assert "ID_GANDA" in _codes(exc)
    viol = next(v for v in exc.value.violations if v["code"] == "ID_GANDA")
    assert "DEV-0001" in viol["record_ids"]


def test_empty_required_text_rejected() -> None:
    doc = _valid_dev_doc(count=2)
    doc["records"][0]["jenis_usaha"] = "   "
    doc["records"][1]["kecamatan"] = ""
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_manifest_data(
            doc,
            kind="PENGEMBANGAN",
            major_groups=MAJOR_GROUPS,
            groups=GROUPS,
        )
    assert "TEKS_WAJIB_KOSONG" in _codes(exc)


def test_invalid_labels_rejected() -> None:
    doc = _valid_dev_doc(count=3)
    doc["records"][0]["label_golongan_pokok"] = "99"
    doc["records"][0]["label_kelompok"] = "99999"
    doc["records"][1]["label_golongan_pokok"] = "10"
    doc["records"][1]["label_kelompok"] = "47111"  # tidak diawali 10
    doc["records"][2]["label_kelompok"] = "10999"  # tidak di kamus
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_manifest_data(
            doc,
            kind="PENGEMBANGAN",
            major_groups=MAJOR_GROUPS,
            groups=GROUPS,
        )
    viol = next(v for v in exc.value.violations if v["code"] == "LABEL_TIDAK_SAH")
    assert viol["total"] == 3


def test_count_not_100_becomes_warning_not_error() -> None:
    doc = _valid_dev_doc(count=10)
    res = manifests.validate_manifest_data(
        doc,
        kind="PENGEMBANGAN",
        major_groups=MAJOR_GROUPS,
        groups=GROUPS,
        active_test_ids={"TEST-0001"},
    )
    assert "JUMLAH_MANIFEST_BUKAN_100" in res.warnings


def test_labels_available_false_when_any_adequate_record_lacks_label() -> None:
    doc = _valid_dev_doc(count=100)
    doc["records"][0]["label_golongan_pokok"] = None
    doc["records"][0]["label_kelompok"] = None
    doc["records"][1]["label_golongan_pokok"] = None
    doc["records"][1]["label_kelompok"] = None
    doc["records"][1]["informasi_tidak_memadai"] = True
    res = manifests.validate_manifest_data(
        doc,
        kind="PENGEMBANGAN",
        major_groups=MAJOR_GROUPS,
        groups=GROUPS,
        active_test_ids={"TEST-0001"},
    )
    assert res.labels_available is False


def test_labels_available_true_when_insufficient_records_have_null_labels() -> None:
    doc = _valid_dev_doc(count=100)
    doc["records"][0]["label_golongan_pokok"] = None
    doc["records"][0]["label_kelompok"] = None
    doc["records"][0]["informasi_tidak_memadai"] = True
    res = manifests.validate_manifest_data(
        doc,
        kind="PENGEMBANGAN",
        major_groups=MAJOR_GROUPS,
        groups=GROUPS,
        active_test_ids={"TEST-0001"},
    )
    assert res.labels_available is True


@pytest.mark.parametrize(
    "bad_name",
    ["../secret.json", "sub/a.json", "sub\\a.json", "foo..bar.json", ".json", "a.txt", "a b.json"],
)
def test_invalid_filename_and_path_traversal_rejected(bad_name: str) -> None:
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_filename(bad_name)
    assert _codes(exc) == ["NAMA_BERKAS_TIDAK_SAH"]


def test_file_exceeding_5mb_rejected(tmp_path) -> None:
    big = tmp_path / "besar.json"
    big.write_bytes(b"{" + b" " * (5 * 1024 * 1024 + 10) + b"}")
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.read_json_file(big)
    assert _codes(exc) == ["FORMAT_TIDAK_DIKENAL"]


def test_offending_record_ids_capped_at_50_with_total() -> None:
    doc = _valid_dev_doc(count=60)
    for rec in doc["records"]:
        rec["split"] = "uji"
    with pytest.raises(manifests.ManifestValidationError) as exc:
        manifests.validate_manifest_data(
            doc,
            kind="PENGEMBANGAN",
            major_groups=MAJOR_GROUPS,
            groups=GROUPS,
        )
    viol = next(v for v in exc.value.violations if v["code"] == "SPLIT_BUKAN_PENGEMBANGAN")
    assert len(viol["record_ids"]) == 50
    assert viol["total"] == 60


def test_synthetic_builder_fixtures_match_validator() -> None:
    files = builder.build_all()
    dev_doc = json.loads(files[builder.DEV_FILE].decode("utf-8"))
    test_ids_doc = json.loads(files[builder.TEST_ID_LIST_FILE].decode("utf-8"))
    # Gunakan semua kode yang muncul pada fixture dev sebagai kamus uji lokal.
    groups = {r["label_kelompok"] for r in dev_doc["records"] if r["label_kelompok"]}
    majors = {r["label_golongan_pokok"] for r in dev_doc["records"] if r["label_golongan_pokok"]}
    test_ids = set(test_ids_doc["record_ids"])

    res = manifests.validate_manifest_data(
        dev_doc,
        kind="PENGEMBANGAN",
        major_groups=majors,
        groups=groups,
        active_test_ids=test_ids,
    )
    assert res.record_count == 100
    assert res.labels_available is True

    for bad_file, expected_code in (
        (builder.WITH_TEST_ID_FILE, "ID_UJI_TERKUNCI"),
        (builder.TEST_SPLIT_FILE, "SPLIT_BUKAN_PENGEMBANGAN"),
        (builder.DUPLICATE_ID_FILE, "ID_GANDA"),
    ):
        bad_doc = json.loads(files[bad_file].decode("utf-8"))
        with pytest.raises(manifests.ManifestValidationError) as exc:
            manifests.validate_manifest_data(
                bad_doc,
                kind="PENGEMBANGAN",
                major_groups=majors,
                groups=groups,
                active_test_ids=test_ids,
            )
        assert expected_code in _codes(exc)
