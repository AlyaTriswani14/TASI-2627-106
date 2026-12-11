"""Status tiga konfigurasi aturan dinas (research R18, KT-143; data-model 003 §5; FR-038–FR-039).

Modul ini hanya membaca versi aktif `rule_versions` dan menurunkan statusnya:
`MENUNGGU_DOKUMEN_DINAS` bila `entries` kosong, `TERISI` bila ada entri.

⏳ Isi aturan pengodean, glosarium P2a, dan padanan klaster menunggu pedoman KBLI DKUKMPP. Modul ini
tidak memuat isi aturan apa pun dan tidak menyediakan pemuat versi baru.
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.services.quality.rules import RuleIntegrityError, RuleLike, load_active_rule, verify_rule

DINAS_RULE_KINDS = ("ATURAN_PENGODEAN_KBLI", "GLOSARIUM_P2A", "PADANAN_KLASTER")
STATUS_WAITING = "MENUNGGU_DOKUMEN_DINAS"
STATUS_FILLED = "TERISI"


@dataclass(frozen=True)
class DinasRuleState:
    """Ringkasan tanpa isi aturan."""

    kind: str
    version_label: str
    content_sha256: str
    status: str
    entry_count: int


def _entries(content: Any) -> list:
    entries = content.get("entries") if isinstance(content, dict) else None
    if not isinstance(entries, list):
        raise RuleIntegrityError("Isi aturan dinas harus memuat daftar `entries`.")
    return entries


def derive_status(content: Any) -> str:
    return STATUS_FILLED if _entries(content) else STATUS_WAITING


def summarize(rule: RuleLike) -> DinasRuleState:
    verify_rule(rule)
    return DinasRuleState(
        kind=rule.kind,
        version_label=rule.version_label,
        content_sha256=rule.content_sha256,
        status=derive_status(rule.content),
        entry_count=len(_entries(rule.content)),
    )


def load_dinas_rules(db: Session) -> dict[str, DinasRuleState]:
    """Status versi aktif ketiga aturan dinas, per jenis."""
    return {kind: summarize(load_active_rule(db, kind)) for kind in DINAS_RULE_KINDS}
