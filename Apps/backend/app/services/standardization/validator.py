"""Validator keluaran adapter `validator-v1` (fitur 003 T106; R12, KT-137; FR-027–FR-028)."""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

VERSION = "validator-v1"

VIOLATION_CODES = (
    "JSON_TIDAK_VALID",
    "STRUKTUR_TIDAK_SESUAI",
    "STATUS_TIDAK_DIKENAL",
    "KODE_FORMAT_SALAH",
    "KODE_TIDAK_ADA_DI_KAMUS",
    "KODE_DI_LUAR_KANDIDAT",
    "HIERARKI_TIDAK_COCOK",
    "GOLONGAN_POKOK_TIDAK_ADA",
    "ALASAN_TERLALU_PANJANG",
)

REQUIRED_KEYS = frozenset({"kode_kbli", "golongan_pokok", "status", "keyakinan", "alasan"})
VALID_STATUSES = frozenset({"TERKODE", "PERLU_VERIFIKASI"})
RETRIEVAL_LLM_CONDITIONS = frozenset({"P1", "P2a", "P2b"})
_CODE_5 = re.compile(r"^\d{5}$")
_CODE_2 = re.compile(r"^\d{2}$")

# Singkatan umum Bahasa Indonesia & satuan agar titik di dalamnya tidak dihitung akhir kalimat.
_ABBREVIATIONS = (
    "a.n.",
    "an.",
    "d.a.",
    "u.p.",
    "y.b.s.",
    "dsb.",
    "dll.",
    "dst.",
    "tsb.",
    "yth.",
    "no.",
    "hal.",
    "hlm.",
    "kb.",
    "kp.",
    "kec.",
    "kab.",
    "prov.",
    "kel.",
    "rt.",
    "rw.",
    "jl.",
    "jln.",
    "dr.",
    "drs.",
    "ir.",
    "hj.",
    "h.",
    "prof.",
    "pt.",
    "cv.",
    "ud.",
    "pd.",
    "tbk.",
    "rp.",
    "kg.",
    "gr.",
    "ml.",
    "lt.",
    "cm.",
    "mm.",
    "km.",
    "ha.",
    "mis.",
    "al.",
    "hub.",
    "telp.",
    "s.d.",
)
_ABBR_RE = re.compile(
    r"(?i)(?<!\w)(?:"
    + "|".join(re.escape(a) for a in sorted(_ABBREVIATIONS, key=len, reverse=True))
    + r")(?=\s|$)"
)
_SENTENCE_SPLIT = re.compile(r"[.!?]+(?=\s|$)")


@dataclass(frozen=True)
class ValidationResult:
    violations: list[str]
    predicted_class: str | None
    predicted_major_group: str | None
    output_status: str | None
    is_abstain: bool
    is_hallucination: bool
    parse_failed: bool


def count_sentences(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        return 0
    cleaned = _ABBR_RE.sub(lambda m: m.group(0).replace(".", "<DOT>"), stripped)
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(cleaned) if p.strip()]
    return len(parts)


def validate_output(
    raw_text: str | None,
    *,
    condition: str,
    kbli_groups: set[str] | frozenset[str],
    kbli_major_groups: set[str] | frozenset[str],
    candidate_codes: Iterable[str] | None = None,
) -> ValidationResult:
    if not raw_text or not isinstance(raw_text, str):
        return ValidationResult(["JSON_TIDAK_VALID"], None, None, None, False, False, True)
    try:
        data = json.loads(raw_text.strip())
    except (json.JSONDecodeError, ValueError):
        return ValidationResult(["JSON_TIDAK_VALID"], None, None, None, False, False, True)
    if not isinstance(data, dict):
        return ValidationResult(["JSON_TIDAK_VALID"], None, None, None, False, False, True)

    violations: list[str] = []

    missing_keys = REQUIRED_KEYS - set(data.keys())
    confidence = data.get("keyakinan")
    reason = data.get("alasan")
    valid_confidence = (
        isinstance(confidence, (int, float))
        and not isinstance(confidence, bool)
        and 0.0 <= float(confidence) <= 1.0
    )
    if missing_keys or not valid_confidence or not isinstance(reason, str):
        violations.append("STRUKTUR_TIDAK_SESUAI")

    status = data.get("status")
    if status not in VALID_STATUSES:
        violations.append("STATUS_TIDAK_DIKENAL")

    code = data.get("kode_kbli")
    major = data.get("golongan_pokok")
    is_abstain_pair = status == "PERLU_VERIFIKASI" and code is None and major is None

    cand_set = set(candidate_codes) if candidate_codes is not None else None
    is_hallucination = False

    if not is_abstain_pair:
        if not isinstance(code, str) or not _CODE_5.match(code):
            violations.append("KODE_FORMAT_SALAH")
        else:
            if code not in kbli_groups:
                violations.append("KODE_TIDAK_ADA_DI_KAMUS")
                is_hallucination = True
            if (
                condition in RETRIEVAL_LLM_CONDITIONS
                and cand_set is not None
                and code not in cand_set
            ):
                violations.append("KODE_DI_LUAR_KANDIDAT")
            if (
                major is None
                or not isinstance(major, str)
                or not _CODE_2.match(major)
                or major != code[:2]
            ):
                violations.append("HIERARKI_TIDAK_COCOK")

        if major is not None:
            if not isinstance(major, str) or not _CODE_2.match(major):
                if "HIERARKI_TIDAK_COCOK" not in violations:
                    violations.append("HIERARKI_TIDAK_COCOK")
            elif major not in kbli_major_groups:
                violations.append("GOLONGAN_POKOK_TIDAK_ADA")

    if isinstance(reason, str) and count_sentences(reason) > 2:
        violations.append("ALASAN_TERLALU_PANJANG")

    if violations:
        return ValidationResult(
            violations=violations,
            predicted_class=None,
            predicted_major_group=None,
            output_status=status if status in VALID_STATUSES else None,
            is_abstain=False,
            is_hallucination=is_hallucination,
            parse_failed=False,
        )

    if is_abstain_pair:
        return ValidationResult(
            violations=[],
            predicted_class=None,
            predicted_major_group=None,
            output_status="PERLU_VERIFIKASI",
            is_abstain=True,
            is_hallucination=False,
            parse_failed=False,
        )

    return ValidationResult(
        violations=[],
        predicted_class=code,
        predicted_major_group=major,
        output_status="TERKODE",
        is_abstain=False,
        is_hallucination=False,
        parse_failed=False,
    )
