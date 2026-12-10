"""Pemuatan dan rendering prompt eksperimen berversi berkas (fitur 003 T105; R13, US5 #3)."""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.standardization import masking

PROMPTS_DIR = Path(__file__).resolve().parents[4] / "experiments" / "prompts"
_SAFE_FILENAME = re.compile(r"^[A-Za-z0-9._-]+\.txt$")
_UNUSED_SLOT = "(tidak dipakai pada kondisi ini)"


class PromptError(ValueError):
    """Berkas prompt tidak sah atau di luar direktori yang diizinkan."""


@dataclass(frozen=True)
class PromptTemplate:
    file: str
    sha256: str
    content: str
    conditions: list[str]


def _conditions_for(filename: str) -> list[str]:
    if filename.startswith("kbli-b1"):
        return ["B1"]
    if filename.startswith("kbli-p1"):
        return ["P1", "P2a", "P2b"]
    return ["B1", "P1", "P2a", "P2b"]


def _resolve_prompt_path(filename: str) -> Path:
    if (
        not isinstance(filename, str)
        or not _SAFE_FILENAME.match(filename)
        or ".." in filename
        or "/" in filename
        or "\\" in filename
    ):
        raise PromptError("Nama berkas prompt tidak sah.")
    base = PROMPTS_DIR.resolve()
    target = (base / filename).resolve()
    if target.parent != base or not target.is_file():
        raise PromptError("Berkas prompt tidak ditemukan di direktori prompt.")
    return target


def load_prompt(filename: str) -> PromptTemplate:
    path = _resolve_prompt_path(filename)
    content = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return PromptTemplate(
        file=filename,
        sha256=digest,
        content=content,
        conditions=_conditions_for(filename),
    )


def list_prompts() -> list[PromptTemplate]:
    base = PROMPTS_DIR.resolve()
    if not base.is_dir():
        return []
    files = sorted(p.name for p in base.iterdir() if p.is_file() and p.suffix == ".txt")
    return [load_prompt(name) for name in files]


def _format_candidates(candidates: Sequence[dict[str, Any]] | None) -> str:
    if not candidates:
        return "(tidak ada kandidat)"
    lines = []
    for c in candidates:
        rank = c.get("rank", "")
        code = c.get("code", "")
        title = c.get("title") or ""
        lines.append(f"{rank}. {code} — {title}".strip())
    return "\n".join(lines)


def _format_glossary(entries: Sequence[dict[str, Any]] | None) -> str:
    if not entries:
        return _UNUSED_SLOT
    lines = []
    for item in entries:
        term = item.get("istilah", "")
        equiv = item.get("padanan", "")
        src = item.get("dokumen_sumber", "")
        ver = item.get("versi_dokumen", "")
        lines.append(f"- {term}: {equiv} ({src}, {ver})")
    return "\n".join(lines)


def _format_examples(examples: Sequence[dict[str, Any]] | None) -> str:
    if not examples:
        return _UNUSED_SLOT
    lines = []
    for ex in examples:
        jt = ex.get("jenis_usaha", "")
        dp = ex.get("deskripsi_produk") or "-"
        kc = ex.get("kecamatan", "")
        lbl = ex.get("label_kelompok") or ex.get("label_golongan_pokok") or ""
        lines.append(f"- Jenis: {jt} | Produk: {dp} | Kec: {kc} -> KBLI: {lbl}")
    return "\n".join(lines)


def render_prompt(
    template: PromptTemplate,
    *,
    condition: str,
    masked_payload: masking.MaskedPayload,
    candidates: Sequence[dict[str, Any]] | None = None,
    glossary_entries: Sequence[dict[str, Any]] | None = None,
    fewshot_examples: Sequence[dict[str, Any]] | None = None,
) -> str:
    wrapped = masking.wrap_payload(masked_payload.payload)
    # Template resmi sudah membungkus `{{data_usaha}}` dengan `<data_usaha>…</data_usaha>`;
    # sisipkan isi JSON yang sudah di-escape agar tidak terjadi pembungkus ganda.
    inner_json = wrapped.removeprefix(masking.DATA_OPEN).removesuffix(masking.DATA_CLOSE)
    text = template.content
    if f"{masking.DATA_OPEN}" in text and "{{data_usaha}}" in text:
        text = text.replace("{{data_usaha}}", inner_json)
    else:
        text = text.replace("{{data_usaha}}", wrapped)

    text = text.replace("{{kandidat}}", _format_candidates(candidates))
    glossary_text = _format_glossary(glossary_entries) if condition == "P2a" else _UNUSED_SLOT
    examples_text = _format_examples(fewshot_examples) if condition == "P2b" else _UNUSED_SLOT
    text = text.replace("{{glosarium}}", glossary_text)
    text = text.replace("{{contoh}}", examples_text)
    return text
