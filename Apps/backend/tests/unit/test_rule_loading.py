"""Pemuatan dan pemeriksaan aturan berversi `rule_versions` (FR-025, FR-026, R13; T021)."""

import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.quality.capital import CAPITAL_RULE_VERSION
from app.services.quality.rules import (
    RuleIntegrityError,
    canonical_sha256,
    verify_rule,
)

MIGRATION_0006 = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "0006_trigger_aturan_fitur_002.py"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0006", MIGRATION_0006)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rule(kind: str, label: str, content: dict, sha: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        kind=kind,
        version_label=label,
        content=content,
        content_sha256=sha if sha is not None else canonical_sha256(content),
    )


def test_canonical_sha_ignores_key_order() -> None:
    assert canonical_sha256({"a": 1, "b": [1, 2]}) == canonical_sha256({"b": [1, 2], "a": 1})
    assert canonical_sha256({"a": 1}) != canonical_sha256({"a": 2})


def test_seed_scale_rule_passes() -> None:
    m = _migration()
    rule = _rule("SKALA_USAHA", m.SCALE_RULE_LABEL, m.SCALE_RULE_CONTENT)
    verify_rule(rule)
    assert m.SCALE_RULE_CONTENT["single_policy"] == {
        "status": "BELUM_AKTIF",
        "decision_reference": None,
    }


def test_checksum_mismatch_rejected() -> None:
    m = _migration()
    tampered = copy.deepcopy(m.SCALE_RULE_CONTENT)
    rule = _rule("SKALA_USAHA", m.SCALE_RULE_LABEL, tampered,
                 sha=canonical_sha256(m.SCALE_RULE_CONTENT))
    tampered["capital_upper_bounds"]["MIKRO"] = 2_000_000_000
    with pytest.raises(RuleIntegrityError):
        verify_rule(rule)


def test_active_single_policy_without_decision_rejected() -> None:
    m = _migration()
    content = copy.deepcopy(m.SCALE_RULE_CONTENT)
    content["single_policy"] = {"status": "AKTIF", "decision_reference": None}
    with pytest.raises(RuleIntegrityError):
        verify_rule(_rule("SKALA_USAHA", "uji-aktif", content))
    content["single_policy"] = {"status": "AKTIF", "decision_reference": "  "}
    with pytest.raises(RuleIntegrityError):
        verify_rule(_rule("SKALA_USAHA", "uji-aktif", content))


def test_capital_rule_version_matches_seeded_rule() -> None:
    m = _migration()
    assert m.CAPITAL_RULE_LABEL == CAPITAL_RULE_VERSION
    verify_rule(_rule("NORMALISASI_MODAL", m.CAPITAL_RULE_LABEL, m.CAPITAL_RULE_CONTENT))


def test_capital_rule_with_other_label_rejected() -> None:
    m = _migration()
    with pytest.raises(RuleIntegrityError):
        verify_rule(_rule("NORMALISASI_MODAL", "modal-v2", m.CAPITAL_RULE_CONTENT))


def test_unknown_kind_rejected() -> None:
    with pytest.raises(RuleIntegrityError):
        verify_rule(_rule("LAINNYA", "x", {}))
