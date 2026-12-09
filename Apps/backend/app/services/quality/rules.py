"""Memuat dan memeriksa aturan berversi `rule_versions` (research R13; FR-025, FR-026).

- Checksum: SHA-256 JSON kanonik (kunci terurut, tanpa spasi, UTF-8), sama dengan migrasi 0006.
- `SKALA_USAHA`: versi dengan `single_policy.status = "AKTIF"` tanpa `decision_reference` ditolak;
  aplikasi tidak pernah menghitung skala tunggal tanpa keputusan dinas tercatat (FR-025).
- `NORMALISASI_MODAL`: label versi harus sama dengan `CAPITAL_RULE_VERSION` di kode, karena logika
  normalisasi berada di kode.
"""

import hashlib
import json
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.rules import RULE_KINDS, RuleVersion
from app.services.quality.capital import CAPITAL_RULE_VERSION


class RuleIntegrityError(RuntimeError):
    """Aturan berversi tidak dapat dipakai (checksum, isi, atau versi tidak sesuai)."""


class RuleLike(Protocol):
    kind: str
    version_label: str
    content: Any
    content_sha256: str


def canonical_sha256(content: Any) -> str:
    encoded = json.dumps(
        content, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def verify_rule(rule: RuleLike) -> None:
    if rule.kind not in RULE_KINDS:
        raise RuleIntegrityError("Jenis aturan tidak dikenal.")
    if canonical_sha256(rule.content) != rule.content_sha256:
        raise RuleIntegrityError("Checksum isi aturan tidak cocok.")
    if rule.kind == "SKALA_USAHA":
        policy = (rule.content or {}).get("single_policy") or {}
        reference = policy.get("decision_reference")
        if policy.get("status") == "AKTIF" and not (
            isinstance(reference, str) and reference.strip()
        ):
            raise RuleIntegrityError(
                "Kebijakan skala tunggal aktif tanpa rujukan keputusan dinas ditolak."
            )
    if rule.kind == "NORMALISASI_MODAL" and rule.version_label != CAPITAL_RULE_VERSION:
        raise RuleIntegrityError("Versi aturan normalisasi modal tidak sama dengan versi kode.")


def load_active_rule(db: Session, kind: str) -> RuleVersion:
    rule = db.scalar(
        select(RuleVersion).where(RuleVersion.kind == kind, RuleVersion.is_active.is_(True))
    )
    if rule is None:
        raise RuleIntegrityError("Belum ada aturan aktif untuk jenis ini.")
    verify_rule(rule)
    return rule
