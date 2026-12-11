"""Status turunan tiga aturan dinas (T018; research R18, KT-143; data-model §5; US6 #1).

Modul `dinas_rules` hanya membaca versi aktif dan menurunkan status. Isi aturan pengodean,
glosarium P2a, dan padanan klaster menunggu pedoman KBLI DKUKMPP dan tidak pernah ditulis di kode.
"""

import importlib.util
import inspect
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.quality.rules import RuleIntegrityError, canonical_sha256
from app.services.standardization import dinas_rules

MIGRATION_0007 = (
    Path(__file__).resolve().parents[2] / "migrations" / "versions" / "0007_skema_fitur_003.py"
)


def _rule(kind: str, content: dict, *, label: str = "menunggu-dokumen-dinas",
          sha: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(kind=kind, version_label=label, content=content,
                           content_sha256=sha if sha is not None else canonical_sha256(content))


def test_kinds_are_the_three_dinas_rules() -> None:
    assert dinas_rules.DINAS_RULE_KINDS == (
        "ATURAN_PENGODEAN_KBLI", "GLOSARIUM_P2A", "PADANAN_KLASTER",
    )


@pytest.mark.parametrize("kind", dinas_rules.DINAS_RULE_KINDS)
def test_empty_entries_means_waiting_for_dinas_document(kind: str) -> None:
    assert dinas_rules.derive_status({"entries": []}) == "MENUNGGU_DOKUMEN_DINAS"
    state = dinas_rules.summarize(_rule(kind, {"entries": []}))
    assert state.status == "MENUNGGU_DOKUMEN_DINAS"
    assert state.entry_count == 0
    assert state.kind == kind and state.version_label == "menunggu-dokumen-dinas"


def test_filled_entries_change_status() -> None:
    # Isi artifisial berlabel uji; bukan aturan dinas.
    content = {"entries": [{"istilah": "istilah-uji-1", "padanan": "padanan sintetis 1",
                            "dokumen_sumber": "uji perangkat lunak", "versi_dokumen": "uji"}]}
    assert dinas_rules.derive_status(content) == "TERISI"
    state = dinas_rules.summarize(_rule("GLOSARIUM_P2A", content, label="uji"))
    assert state.status == "TERISI" and state.entry_count == 1


@pytest.mark.parametrize("content", [{}, {"entries": None}, {"entries": "x"}, {"entries": {}}])
def test_malformed_content_rejected(content: dict) -> None:
    with pytest.raises(RuleIntegrityError):
        dinas_rules.derive_status(content)


def test_checksum_mismatch_rejected() -> None:
    with pytest.raises(RuleIntegrityError):
        dinas_rules.summarize(_rule("PADANAN_KLASTER", {"entries": []}, sha="0" * 64))


def test_summary_never_carries_rule_content() -> None:
    state = dinas_rules.summarize(_rule("ATURAN_PENGODEAN_KBLI", {"entries": []}))
    assert set(vars(state)) == {"kind", "version_label", "content_sha256", "status",
                                "entry_count"}


def test_module_holds_no_rule_content() -> None:
    """Tidak ada isi aturan di modul: hanya nama jenis dan nama status sebagai konstanta."""
    constants = {
        name: value for name, value in vars(dinas_rules).items()
        if name.isupper() and not inspect.ismodule(value)
    }
    assert set(constants) <= {"DINAS_RULE_KINDS", "STATUS_WAITING", "STATUS_FILLED"}
    assert "entries\": [{" not in inspect.getsource(dinas_rules)


def test_migration_0007_seeds_empty_versions() -> None:
    spec = importlib.util.spec_from_file_location("migration_0007", MIGRATION_0007)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.DINAS_RULE_CONTENT == {"entries": []}
    assert module.DINAS_RULE_LABEL == "menunggu-dokumen-dinas"
    assert module.DINAS_RULE_KINDS == dinas_rules.DINAS_RULE_KINDS
