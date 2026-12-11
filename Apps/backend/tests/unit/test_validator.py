"""Uji unit validator keluaran model `validator-v1` (fitur 003 T089; R12, FR-027)."""

import json

from app.services.standardization import validator

KBLI_MAJORS = {"01", "10", "47"}
KBLI_GROUPS = {"01111", "10794", "47111"}
CANDIDATES = {"10794", "47111"}


def _json(**overrides) -> str:
    base = {
        "kode_kbli": "10794",
        "golongan_pokok": "10",
        "status": "TERKODE",
        "keyakinan": 0.9,
        "alasan": "Usaha membuat keripik pisang.",
    }
    base.update(overrides)
    return json.dumps(base)


def test_valid_output_passes_with_prediction() -> None:
    res = validator.validate_output(
        _json(),
        condition="P1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
        candidate_codes=CANDIDATES,
    )
    assert res.violations == []
    assert res.predicted_class == "10794"
    assert res.predicted_major_group == "10"
    assert res.output_status == "TERKODE"
    assert res.is_abstain is False
    assert res.is_hallucination is False


def test_abstain_null_with_perlu_verifikasi_is_valid_not_violation() -> None:
    res = validator.validate_output(
        _json(kode_kbli=None, golongan_pokok=None, status="PERLU_VERIFIKASI", keyakinan=0.2),
        condition="P1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
        candidate_codes=CANDIDATES,
    )
    assert res.violations == []
    assert res.is_abstain is True
    assert res.predicted_class is None
    assert res.predicted_major_group is None
    assert res.output_status == "PERLU_VERIFIKASI"


def test_json_tidak_valid() -> None:
    res = validator.validate_output(
        "{bukan json",
        condition="P1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
        candidate_codes=CANDIDATES,
    )
    assert res.violations == ["JSON_TIDAK_VALID"]
    assert res.predicted_class is None
    assert res.parse_failed is True


def test_struktur_tidak_sesuai() -> None:
    res = validator.validate_output(
        json.dumps({"kode_kbli": "10794"}),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
    )
    assert "STRUKTUR_TIDAK_SESUAI" in res.violations
    assert res.predicted_class is None


def test_status_tidak_dikenal() -> None:
    res = validator.validate_output(
        _json(status="SELESAI"),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
    )
    assert res.violations == ["STATUS_TIDAK_DIKENAL"]
    assert res.predicted_class is None


def test_kode_format_salah() -> None:
    res = validator.validate_output(
        _json(kode_kbli="1079", golongan_pokok="10"),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
    )
    assert "KODE_FORMAT_SALAH" in res.violations
    assert res.predicted_class is None


def test_kode_tidak_ada_di_kamus_marks_hallucination() -> None:
    res = validator.validate_output(
        _json(kode_kbli="99999", golongan_pokok="99"),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
    )
    assert "KODE_TIDAK_ADA_DI_KAMUS" in res.violations
    assert "GOLONGAN_POKOK_TIDAK_ADA" in res.violations
    assert res.is_hallucination is True
    assert res.predicted_class is None


def test_kode_di_luar_kandidat_only_for_retrieval_conditions() -> None:
    # Pada P1/P2a/P2b harus ditolak.
    for cond in ("P1", "P2a", "P2b"):
        res = validator.validate_output(
            _json(kode_kbli="01111", golongan_pokok="01"),
            condition=cond,
            kbli_groups=KBLI_GROUPS,
            kbli_major_groups=KBLI_MAJORS,
            candidate_codes=CANDIDATES,
        )
        assert "KODE_DI_LUAR_KANDIDAT" in res.violations
        assert res.predicted_class is None

    # Pada B1 tidak boleh memeriksa daftar kandidat.
    res_b1 = validator.validate_output(
        _json(kode_kbli="01111", golongan_pokok="01"),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
        candidate_codes=set(),
    )
    assert res_b1.violations == []
    assert res_b1.predicted_class == "01111"


def test_hierarki_tidak_cocok_and_golongan_pokok_tidak_ada() -> None:
    res = validator.validate_output(
        _json(kode_kbli="10794", golongan_pokok="47"),
        condition="P1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
        candidate_codes=CANDIDATES,
    )
    assert res.violations == ["HIERARKI_TIDAK_COCOK"]
    assert res.predicted_class is None


def test_alasan_terlalu_panjang_with_abbreviation_exceptions() -> None:
    # Dua kalimat yang memuat singkatan umum harus tetap sah.
    ok = validator.validate_output(
        _json(alasan="Produksi a.n. usaha kecil kec. Balige, kab. Toba. Kapasitas 2.5 kg dst."),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
    )
    assert ok.violations == []

    # Tiga kalimat harus ditolak.
    too_long = validator.validate_output(
        _json(alasan="Kalimat pertama. Kalimat kedua! Kalimat ketiga?"),
        condition="B1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
    )
    assert too_long.violations == ["ALASAN_TERLALU_PANJANG"]
    assert too_long.predicted_class is None


def test_collects_multiple_violations_and_keeps_predictions_null() -> None:
    res = validator.validate_output(
        _json(
            kode_kbli="88888",
            golongan_pokok="77",
            status="NGACO",
            alasan="Satu. Dua. Tiga.",
        ),
        condition="P1",
        kbli_groups=KBLI_GROUPS,
        kbli_major_groups=KBLI_MAJORS,
        candidate_codes=CANDIDATES,
    )
    assert set(res.violations) == {
        "STATUS_TIDAK_DIKENAL",
        "KODE_TIDAK_ADA_DI_KAMUS",
        "KODE_DI_LUAR_KANDIDAT",
        "HIERARKI_TIDAK_COCOK",
        "GOLONGAN_POKOK_TIDAK_ADA",
        "ALASAN_TERLALU_PANJANG",
    }
    assert res.predicted_class is None
    assert res.predicted_major_group is None
