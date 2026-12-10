"""Runner benchmark pengembangan (fitur 003 T109; FR-029–FR-036, R15–R16).

- `create_run`: menjalankan pemeriksaan awal sebelum antre (`ANTRE` atau `DITOLAK` tanpa
  pemanggilan), membekukan konfigurasi beserta SHA-256, dan memakai `execute_idempotent`.
- `process_next_run`: mengambil satu run `ANTRE` tertua (`FOR UPDATE SKIP LOCKED`), menandainya
  `BERJALAN`, menjalankan penyamaran, retrieval, adapter (timeout/retry terbatas, ulangan/sampel
  tanpa cache), pemeriksaan privasi keluaran mentah, dan validator, lalu mengomit kemajuan per
  record. Tabel `businesses` tidak pernah disentuh (FR-041).
"""

import hashlib
import json
import random
import time
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.logging_config import log_event
from app.models.benchmark import (
    SIMULATION_LABEL,
    BenchmarkRecordResult,
    BenchmarkRun,
    DevManifest,
    ModelCall,
)
from app.models.kbli import KbliEntry
from app.models.retrieval import RetrievalIndex
from app.models.users import User
from app.models.wilayah import ReferenceVersion
from app.schemas.benchmark import BenchmarkRunCreateInput
from app.schemas.errors import AppError, FieldError
from app.services.idempotency import execute_idempotent, request_hash
from app.services.standardization import (
    adapters,
    dinas_rules,
    manifests,
    masking,
    metrics,
    prompts,
    research_guard,
    retrieval,
    text_normalizer,
    validator,
)
from app.services.standardization.vector_store import detect_vector_backend
from app.settings import Settings, get_settings

BENCHMARK_RUN_CREATE_OP = "BENCHMARK_RUN_CREATE"
TARIFF_FILE = Path(__file__).resolve().parents[4] / "experiments" / "configs" / "tarif-model.json"
DEFAULT_FEWSHOT_SEED = 20261210
_LLM_CONDITIONS = frozenset({"B1", "P1", "P2a", "P2b"})


def _now() -> datetime:
    return datetime.now(UTC)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _active_kbli_version(session: Session) -> ReferenceVersion | None:
    return session.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )


def _kbli_code_sets(session: Session, version_id: uuid.UUID | None) -> tuple[set[str], set[str]]:
    if version_id is None:
        return set(), set()
    rows = session.execute(
        select(KbliEntry.level, KbliEntry.code).where(
            KbliEntry.version_id == version_id,
            KbliEntry.level.in_(("GOLONGAN_POKOK", "KELOMPOK")),
        )
    ).all()
    majors = {code for lvl, code in rows if lvl == "GOLONGAN_POKOK"}
    groups = {code for lvl, code in rows if lvl == "KELOMPOK"}
    return majors, groups


def _latest_index(
    session: Session, kind: str, kbli_version_id: uuid.UUID | None
) -> RetrievalIndex | None:
    if kbli_version_id is not None:
        matched = session.scalar(
            select(RetrievalIndex)
            .where(
                RetrievalIndex.kind == kind,
                RetrievalIndex.kbli_version_id == kbli_version_id,
            )
            .order_by(RetrievalIndex.created_at.desc())
            .limit(1)
        )
        if matched is not None:
            return matched
    return session.scalar(
        select(RetrievalIndex)
        .where(RetrievalIndex.kind == kind)
        .order_by(RetrievalIndex.created_at.desc())
        .limit(1)
    )


def list_glossary_fixtures(mode: str, settings: Settings | None = None) -> list[dict[str, str]]:
    if mode != "development":
        return []
    settings = settings or get_settings()
    syn_dir = settings.manifest_directories().get("synthetic")
    if syn_dir is None or not syn_dir.is_dir():
        return []
    items: list[dict[str, str]] = []
    for path in sorted(syn_dir.glob("glosarium*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("format") == "glosarium-uji-v1":
            items.append(
                {"file": path.name, "label": str(doc.get("label") or "uji perangkat lunak")}
            )
    return items


def _load_glossary_fixture(
    fixture_file: str, settings: Settings
) -> tuple[str, str, list[dict[str, Any]]]:
    try:
        manifests.validate_filename(fixture_file)
    except manifests.ManifestValidationError as exc:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[
                FieldError(
                    field="glossary.fixture_file", message="Nama berkas glosarium tidak sah."
                )
            ],
        ) from exc
    syn_dir = settings.manifest_directories().get("synthetic")
    if syn_dir is None:
        raise AppError(
            "VALIDATION_ERROR",
            fields=[
                FieldError(
                    field="glossary.fixture_file", message="Direktori fixture tidak tersedia."
                )
            ],
        )
    target = (syn_dir.resolve() / fixture_file).resolve()
    if target.parent != syn_dir.resolve() or not target.is_file():
        raise AppError(
            "VALIDATION_ERROR",
            fields=[
                FieldError(
                    field="glossary.fixture_file",
                    message="Berkas glosarium fixture tidak ditemukan.",
                )
            ],
        )
    raw = target.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    doc = json.loads(raw.decode("utf-8"))
    if not isinstance(doc, dict) or doc.get("format") != "glosarium-uji-v1":
        raise AppError(
            "VALIDATION_ERROR",
            fields=[
                FieldError(
                    field="glossary.fixture_file", message="Format glosarium fixture tidak sah."
                )
            ],
        )
    entries = doc.get("entries") if isinstance(doc.get("entries"), list) else []
    label = str(doc.get("label") or "uji perangkat lunak")
    return sha, label, entries


def _load_tariffs() -> dict[str, Any]:
    if not TARIFF_FILE.is_file():
        return {"entries": []}
    return json.loads(TARIFF_FILE.read_text(encoding="utf-8"))


def _compute_cost(
    tariffs: dict[str, Any],
    *,
    adapter_name: str,
    tokens_in: int | None,
    tokens_out: int | None,
) -> tuple[Decimal | None, str | None, str | None, str | None]:
    entries = tariffs.get("entries") or []
    if not entries:
        return None, None, None, "tarif bertanggal belum tersedia"
    if tokens_in is None or tokens_out is None:
        return None, None, None, "token tidak diketahui untuk menghitung biaya"
    for entry in entries:
        if entry.get("model") == adapter_name:
            in_rate = Decimal(str(entry["price_per_1k_in"]))
            out_rate = Decimal(str(entry["price_per_1k_out"]))
            cost = (Decimal(tokens_in) * in_rate + Decimal(tokens_out) * out_rate) / Decimal(1000)
            return (
                cost,
                str(entry.get("currency", "USD")),
                str(entry.get("ref", "tarif-model")),
                None,
            )
    return None, None, None, "tarif bertanggal belum tersedia"


def expand_configs(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Urai grid konfigurasi menjadi daftar `{config_key, condition, k, fusion}`."""
    expanded: list[dict[str, Any]] = []
    fusion_method = config["fusion"]["method"]
    for cond in config["conditions"]:
        if cond == "B1":
            expanded.append(
                {
                    "config_key": metrics.build_config_key("B1", None, None),
                    "condition": "B1",
                    "k": None,
                    "fusion": None,
                }
            )
        else:
            for k in config["k_values"]:
                expanded.append(
                    {
                        "config_key": metrics.build_config_key(cond, k, fusion_method),
                        "condition": cond,
                        "k": k,
                        "fusion": fusion_method,
                    }
                )
    return expanded


def _resolve_prompt_templates(
    conditions: Sequence[str], prompt_file: str | None
) -> dict[str, prompts.PromptTemplate]:
    selected: dict[str, prompts.PromptTemplate] = {}
    need_p = bool(set(conditions) & {"P1", "P2a", "P2b"})
    need_b1 = "B1" in conditions

    if need_p:
        fname = prompt_file or "kbli-p1-v0.txt"
        try:
            tmpl = prompts.load_prompt(fname)
        except prompts.PromptError as exc:
            raise AppError(
                "VALIDATION_ERROR",
                fields=[
                    FieldError(
                        field="prompt_file", message="Berkas prompt tidak ditemukan atau tidak sah."
                    )
                ],
            ) from exc
        if not (set(tmpl.conditions) & {"P1", "P2a", "P2b"}):
            raise AppError(
                "VALIDATION_ERROR",
                fields=[
                    FieldError(
                        field="prompt_file",
                        message="Prompt yang dipilih tidak cocok untuk P1/P2a/P2b.",
                    )
                ],
            )
        selected["P"] = tmpl

    if need_b1:
        b1_name = prompt_file if (not need_p and prompt_file) else "kbli-b1-v0.txt"
        try:
            tmpl_b1 = prompts.load_prompt(b1_name)
        except prompts.PromptError as exc:
            raise AppError(
                "VALIDATION_ERROR",
                fields=[
                    FieldError(
                        field="prompt_file",
                        message="Berkas prompt B1 tidak ditemukan atau tidak sah.",
                    )
                ],
            ) from exc
        if "B1" not in tmpl_b1.conditions:
            raise AppError(
                "VALIDATION_ERROR",
                fields=[
                    FieldError(
                        field="prompt_file", message="Prompt yang dipilih tidak cocok untuk B1."
                    )
                ],
            )
        selected["B1"] = tmpl_b1

    return selected


def _pick_fewshot_records(
    records: Sequence[dict[str, Any]], count: int, seed: int
) -> list[dict[str, Any]]:
    eligible = [
        r
        for r in records
        if not r.get("informasi_tidak_memadai", False)
        and r.get("label_golongan_pokok") is not None
        and r.get("label_kelompok") is not None
    ]
    if len(eligible) < count:
        return []
    rng = random.Random(seed)
    return rng.sample(eligible, count)


def _sanitized_examples(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Contoh few-shot disamarkan terlebih dahulu agar tidak pernah menyertakan nilai sensitif."""
    out: list[dict[str, Any]] = []
    for rec in records:
        ctx = rec.get("konteks_penyamaran") or {}
        masked = masking.build_payload(
            business_type=rec.get("jenis_usaha"),
            product_description=rec.get("deskripsi_produk"),
            district_name=rec.get("kecamatan"),
            owner_name=ctx.get("nama_pemilik"),
            business_name=ctx.get("nama_usaha"),
        )
        out.append(
            {
                "record_id": rec["record_id"],
                "jenis_usaha": masked.payload["jenis_usaha"],
                "deskripsi_produk": masked.payload["deskripsi_produk"],
                "kecamatan": masked.payload["kecamatan"],
                "label_golongan_pokok": rec.get("label_golongan_pokok"),
                "label_kelompok": rec.get("label_kelompok"),
            }
        )
    return out


def create_run(
    session: Session,
    user: User,
    body: BenchmarkRunCreateInput,
    *,
    idempotency_key: uuid.UUID,
    vector_backend: str | None = None,
    settings: Settings | None = None,
) -> BenchmarkRun:
    settings = settings or get_settings()
    manifest_row = session.get(DevManifest, body.manifest_id)
    if manifest_row is None or manifest_row.kind != "PENGEMBANGAN":
        raise AppError(
            "VALIDATION_ERROR",
            fields=[
                FieldError(field="manifest_id", message="Manifest pengembangan tidak ditemukan.")
            ],
        )

    prompt_templates = _resolve_prompt_templates(body.conditions, body.prompt_file)
    if body.glossary.source == "FIXTURE":
        assert body.glossary.fixture_file is not None
        glossary_sha, glossary_label, glossary_entries = _load_glossary_fixture(
            body.glossary.fixture_file, settings
        )
        glossary_info: dict[str, Any] = {
            "source": "FIXTURE",
            "file": body.glossary.fixture_file,
            "label": glossary_label,
            "sha256": glossary_sha,
            "entry_count": len(glossary_entries),
        }
        glossary_status = "TERISI"
    else:
        rules = dinas_rules.load_dinas_rules(session)
        g_rule = rules["GLOSARIUM_P2A"]
        glossary_status = g_rule.status
        glossary_info = {
            "source": "AKTIF",
            "version_label": g_rule.version_label,
            "status": g_rule.status,
            "sha256": g_rule.content_sha256,
            "entry_count": g_rule.entry_count,
        }

    fewshot_seed = (
        body.fewshot_seed
        if body.fewshot_seed is not None
        else (DEFAULT_FEWSHOT_SEED if "P2b" in body.conditions else None)
    )
    frozen_config = body.model_dump(mode="json")
    frozen_config["fewshot_seed"] = fewshot_seed
    config_sha = _sha256_json(frozen_config)
    digest = request_hash(frozen_config)

    def _action() -> BenchmarkRun:
        mode = settings.APP_MODE
        vb = vector_backend or detect_vector_backend(session)
        kbli_version = _active_kbli_version(session)
        kbli_vid = kbli_version.id if kbli_version else None
        majors, groups = _kbli_code_sets(session, kbli_vid)
        bm25_idx = _latest_index(session, "BM25", kbli_vid)
        emb_idx = _latest_index(session, "EMBEDDING", kbli_vid)

        test_list_row, active_test_ids = manifests.load_active_test_ids(session, settings)
        read_res = manifests.read_manifest_for_run(
            session,
            manifest_row,
            major_groups=majors,
            groups=groups,
            active_test_ids=active_test_ids,
            settings=settings,
        )

        adapter = adapters.build_adapter(
            body.adapter.kind,
            settings,
            scenario=body.adapter.simulation_scenario or "NORMAL",
        )

        reasons: list[dict[str, str]] = []
        reasons.extend(
            research_guard.check_manifest_run(
                mode,
                checksum_matched=read_res.checksum_matched,
                has_test_overlap_or_invalid_split=read_res.has_test_overlap_or_invalid_split,
                dataset_label=manifest_row.dataset_label,
                record_count=manifest_row.record_count,
                active_test_list_label=test_list_row.dataset_label if test_list_row else None,
            )
        )
        reasons.extend(research_guard.check_kbli_version(mode, kbli_version))
        reasons.extend(
            research_guard.check_retrieval(
                mode,
                conditions=body.conditions,
                retrieval_mode=body.retrieval_mode,
                kbli_version_id=kbli_vid,
                bm25_index=bm25_idx,
                embedding_index=emb_idx,
                vector_backend=vb,
            )
        )
        reasons.extend(
            research_guard.check_adapter(
                mode,
                conditions=body.conditions,
                adapter_kind=adapter.kind,
                adapter_status=adapter.status(),
            )
        )
        reasons.extend(
            research_guard.check_dinas_glossary(
                mode,
                conditions=body.conditions,
                glossary_source=body.glossary.source,
                glossary_status=glossary_status,
            )
        )

        eligible_count = sum(
            1
            for r in read_res.records
            if not r.get("informasi_tidak_memadai", False)
            and r.get("label_golongan_pokok") is not None
            and r.get("label_kelompok") is not None
        )
        reasons.extend(
            research_guard.check_fewshot(
                conditions=body.conditions,
                fewshot_count=body.fewshot_count,
                eligible_count=eligible_count,
            )
        )

        fewshot_info: dict[str, Any] | None = None
        if "P2b" in body.conditions and body.fewshot_count and fewshot_seed is not None:
            picked = _pick_fewshot_records(read_res.records, body.fewshot_count, fewshot_seed)
            if picked:
                ex_ids = [r["record_id"] for r in picked]
                fewshot_info = {
                    "count": body.fewshot_count,
                    "seed": fewshot_seed,
                    "example_record_ids": ex_ids,
                    "sha256": _sha256_json(ex_ids),
                }

        uses_llm = bool(set(body.conditions) & _LLM_CONDITIONS)
        uses_hybrid = (
            bool(set(body.conditions) & {"P1", "P2a", "P2b"}) and body.retrieval_mode == "HIBRIDA"
        )
        is_simulated = bool(
            (uses_llm and adapter.is_simulated)
            or (uses_hybrid and emb_idx is not None and emb_idx.is_simulated)
            or manifest_row.dataset_label == "SINTETIS"
            or (test_list_row is not None and test_list_row.dataset_label == "SINTETIS")
            or body.glossary.source == "FIXTURE"
        )
        sim_label = SIMULATION_LABEL if is_simulated else None

        run_manifest = {
            "label": sim_label,
            "kbli_version": (
                {
                    "id": str(kbli_version.id),
                    "version_label": kbli_version.version_label,
                    "source_sha256": kbli_version.source_sha256,
                    "pdf_match_status": kbli_version.pdf_match_status,
                }
                if kbli_version
                else None
            ),
            "indexes": {
                "bm25": (
                    {
                        "id": str(bm25_idx.id),
                        "kbli_version_id": str(bm25_idx.kbli_version_id),
                        "indexed_text_sha256": bm25_idx.indexed_text_sha256,
                        "content_sha256": bm25_idx.content_sha256,
                    }
                    if bm25_idx
                    else None
                ),
                "embedding": (
                    {
                        "id": str(emb_idx.id),
                        "kbli_version_id": str(emb_idx.kbli_version_id),
                        "model_name": emb_idx.embedding_model_name,
                        "model_version": emb_idx.embedding_model_version,
                        "is_simulated": emb_idx.is_simulated,
                        "content_sha256": emb_idx.content_sha256,
                    }
                    if emb_idx
                    else None
                ),
            },
            "vector_backend": vb,
            "adapter": (
                {
                    "kind": adapter.kind,
                    "name": adapter.name,
                    "model_version": adapter.model_version,
                    "is_simulated": adapter.is_simulated,
                }
                if uses_llm
                else None
            ),
            "prompts": [
                {
                    "file": t.file,
                    "sha256": t.sha256,
                    "conditions": t.conditions,
                    "content": t.content,
                }
                for t in prompt_templates.values()
            ],
            "glossary": glossary_info,
            "fewshot": fewshot_info,
            "versions": {
                "normalizer": text_normalizer.VERSION,
                "masking": masking.VERSION,
                "validator": validator.VERSION,
            },
            "config": frozen_config,
        }

        expanded = expand_configs(frozen_config)
        rejected = bool(reasons)
        run = BenchmarkRun(
            id=uuid.uuid4(),
            status="DITOLAK" if rejected else "ANTRE",
            mode=mode,
            config=frozen_config,
            config_sha256=config_sha,
            manifest_id=manifest_row.id,
            manifest_sha256=manifest_row.sha256,
            test_id_list_id=test_list_row.id if test_list_row else None,
            run_manifest=run_manifest,
            is_simulated=is_simulated,
            simulation_label=sim_label,
            rejection_reasons=reasons,
            progress_done=0,
            progress_total=0 if rejected else len(expanded) * manifest_row.record_count,
            created_by=user.id,
            idempotency_key=idempotency_key,
        )
        session.add(run)
        session.flush()
        return run

    run_id, _ = execute_idempotent(
        session,
        user_id=user.id,
        key=idempotency_key,
        operation=BENCHMARK_RUN_CREATE_OP,
        digest=digest,
        response_status=201,
        action=_action,
    )
    run = session.get(BenchmarkRun, run_id)
    assert run is not None
    log_event("benchmark_run_created", run_id=run.id, status=run.status, total=run.progress_total)
    return run


def _log_model_call(
    session: Session,
    *,
    run_id: uuid.UUID,
    record_id: str | None,
    config_key: str | None,
    call_kind: str,
    attempt: int,
    sample_index: int | None,
    adapter_kind: str,
    adapter_name: str,
    model_version: str,
    params: dict[str, Any],
    status: str,
    duration_ms: int,
    tokens_in: int | None,
    tokens_out: int | None,
    token_null_reason: str | None,
    tariffs: dict[str, Any],
) -> dict[str, Any]:
    cost, cost_currency, tariff_ref, cost_null_reason = _compute_cost(
        tariffs, adapter_name=adapter_name, tokens_in=tokens_in, tokens_out=tokens_out
    )
    call = ModelCall(
        id=uuid.uuid4(),
        run_id=run_id,
        record_id=record_id,
        config_key=config_key,
        call_kind=call_kind,
        attempt=attempt,
        sample_index=sample_index,
        adapter_kind=adapter_kind,
        adapter_name=adapter_name,
        model_version=model_version,
        params=params,
        status=status,
        duration_ms=duration_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        token_null_reason=token_null_reason,
        cost=cost,
        cost_currency=cost_currency,
        tariff_ref=tariff_ref,
        cost_null_reason=cost_null_reason,
        cache_used=False,
    )
    session.add(call)
    return {
        "config_key": config_key,
        "record_id": record_id,
        "call_kind": call_kind,
        "duration_ms": duration_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "token_null_reason": token_null_reason,
        "cost": cost,
        "cost_null_reason": cost_null_reason,
    }


def _invoke_with_retries(
    session: Session,
    *,
    run_id: uuid.UUID,
    config_key: str,
    adapter: adapters.ModelAdapter,
    req_base: dict[str, Any],
    call_kind: str,
    sample_index: int | None,
    max_retries: int,
    tariffs: dict[str, Any],
    collected_calls: list[dict[str, Any]],
) -> adapters.AdapterResponse:
    """Jalankan satu pemanggilan model (dan retry bila timeout/gagal transport)."""
    attempt = 1
    while True:
        current_kind = call_kind if attempt == 1 else "RETRY"
        req = adapters.AdapterRequest(
            **req_base, call_kind=current_kind, attempt=attempt, sample_index=sample_index
        )
        t0 = time.perf_counter()
        resp = adapter.generate(req)
        dur = max(0, int((time.perf_counter() - t0) * 1000))

        # Status di model_calls untuk respons validasi ditentukan nanti setelah validasi;
        # saat retry/ulangan/sampel yang gagal langsung dicatat dengan status adapter.
        if resp.status in {"TIMEOUT", "GAGAL"}:
            collected_calls.append(
                _log_model_call(
                    session,
                    run_id=run_id,
                    record_id=req.record_id,
                    config_key=config_key,
                    call_kind=current_kind,
                    attempt=attempt,
                    sample_index=sample_index,
                    adapter_kind=adapter.kind,
                    adapter_name=adapter.name or "-",
                    model_version=adapter.model_version,
                    params=adapter.params(req),
                    status=resp.status,
                    duration_ms=dur,
                    tokens_in=resp.tokens_in,
                    tokens_out=resp.tokens_out,
                    token_null_reason=resp.token_null_reason,
                    tariffs=tariffs,
                )
            )
            if attempt <= max_retries:
                attempt += 1
                continue
            return resp

        # Untuk respons BERHASIL, simpan metadata panggilan untuk dicatat setelah validasi.
        req_base["_last_call_meta"] = {
            "call_kind": current_kind,
            "attempt": attempt,
            "duration_ms": dur,
            "params": adapter.params(req),
        }
        return resp


def _execute_run(session: Session, run: BenchmarkRun, settings: Settings) -> None:
    manifest_row = session.get(DevManifest, run.manifest_id)
    assert manifest_row is not None
    rm = run.run_manifest
    cfg = run.config

    kbli_info = rm.get("kbli_version")
    kbli_vid = uuid.UUID(kbli_info["id"]) if kbli_info else None
    majors, groups = _kbli_code_sets(session, kbli_vid)

    bm25_info = (rm.get("indexes") or {}).get("bm25")
    emb_info = (rm.get("indexes") or {}).get("embedding")
    bm25_idx = session.get(RetrievalIndex, uuid.UUID(bm25_info["id"])) if bm25_info else None
    emb_idx = session.get(RetrievalIndex, uuid.UUID(emb_info["id"])) if emb_info else None
    vb = rm.get("vector_backend") or "python"

    _, active_test_ids = manifests.load_active_test_ids(session, settings)
    read_res = manifests.read_manifest_for_run(
        session,
        manifest_row,
        major_groups=majors,
        groups=groups,
        active_test_ids=active_test_ids,
        settings=settings,
    )
    if not read_res.checksum_matched or read_res.has_test_overlap_or_invalid_split:
        raise RuntimeError("Manifest berubah atau tidak sah saat eksekusi dimulai.")

    records = read_res.records
    tariffs = _load_tariffs()

    # Glosarium P2a (hanya bila P2a ada).
    glossary_entries: list[dict[str, Any]] = []
    if "P2a" in cfg["conditions"]:
        if cfg["glossary"]["source"] == "FIXTURE":
            _, _, glossary_entries = _load_glossary_fixture(
                cfg["glossary"]["fixture_file"], settings
            )
        else:
            from app.services.quality.rules import load_active_rule

            rule = load_active_rule(session, "GLOSARIUM_P2A")
            glossary_entries = list(rule.content.get("entries") or [])

    # Contoh P2b (dikeluarkan dari semua konfigurasi run ini).
    example_ids: set[str] = set()
    fewshot_examples: list[dict[str, Any]] = []
    if rm.get("fewshot"):
        example_ids = set(rm["fewshot"]["example_record_ids"])
        by_id = {r["record_id"]: r for r in records}
        fewshot_examples = _sanitized_examples(
            [by_id[eid] for eid in rm["fewshot"]["example_record_ids"]]
        )

    # Template prompt dari salinan beku `run_manifest`.
    prompt_by_cond: dict[str, prompts.PromptTemplate] = {}
    for p in rm.get("prompts") or []:
        tmpl = prompts.PromptTemplate(
            file=p["file"],
            sha256=p["sha256"],
            content=p["content"],
            conditions=p["conditions"],
        )
        for cond in p["conditions"]:
            prompt_by_cond[cond] = tmpl

    adapter_cfg = cfg["adapter"]
    adapter = adapters.build_adapter(
        adapter_cfg["kind"],
        settings,
        scenario=adapter_cfg.get("simulation_scenario") or "NORMAL",
    )

    expanded = expand_configs(cfg)
    recorded_results: list[dict[str, Any]] = []
    recorded_calls: list[dict[str, Any]] = []

    for cfg_item in expanded:
        ck = cfg_item["config_key"]
        condition = cfg_item["condition"]
        k_val = cfg_item["k"]
        fusion_method = cfg_item["fusion"]

        for rec in records:
            rid = rec["record_id"]
            ctx = rec.get("konteks_penyamaran") or {}
            owner_name = ctx.get("nama_pemilik")
            business_name = ctx.get("nama_usaha")
            masked = masking.build_payload(
                business_type=rec.get("jenis_usaha"),
                product_description=rec.get("deskripsi_produk"),
                district_name=rec.get("kecamatan"),
                owner_name=owner_name,
                business_name=business_name,
            )

            if rid in example_ids:
                exclusion_reason: str | None = "CONTOH_P2B"
            elif rec.get("informasi_tidak_memadai"):
                exclusion_reason = "INFORMASI_TIDAK_MEMADAI"
            elif rec.get("label_golongan_pokok") is None:
                exclusion_reason = "TANPA_LABEL"
            else:
                exclusion_reason = None

            # Retrieval (kecuali B1).
            cand_dicts: list[dict[str, Any]] = []
            if condition == "B1":
                retrieval_status = "TIDAK_DIJALANKAN"
            else:
                r_mode = "BM25_SAJA" if condition == "B0" else cfg["retrieval_mode"]
                fusion_cfg = cfg["fusion"]
                r_cfg = retrieval.RetrievalConfig(
                    k=int(k_val),
                    fusion_method=str(fusion_method),
                    rrf_c=int(fusion_cfg.get("rrf_c") or 60),
                    linear_weight_bm25=(
                        float(fusion_cfg["linear_weight_bm25"])
                        if fusion_cfg.get("linear_weight_bm25") is not None
                        else 0.5
                    ),
                    pool_size=int(fusion_cfg["pool_size"]),
                    retrieval_mode=r_mode,
                )
                r_t0 = time.perf_counter()
                r_res = retrieval.retrieve(
                    session,
                    masked,
                    kbli_version_id=kbli_vid,
                    config=r_cfg,
                    vector_backend=vb,
                    bm25_index=bm25_idx,
                    embedding_index=emb_idx,
                )
                r_dur = max(0, int((time.perf_counter() - r_t0) * 1000))
                retrieval_status = r_res.status
                cand_dicts = [
                    {
                        "rank": c.rank,
                        "code": c.code,
                        "major_group": c.code[:2],
                        "title": c.title,
                        "fused_score": c.fused_score,
                        "bm25_rank": c.bm25_rank,
                        "bm25_score": c.bm25_score,
                        "bm25_status": c.bm25_status,
                        "embedding_rank": c.embedding_rank,
                        "embedding_score": c.embedding_score,
                        "embedding_status": c.embedding_status,
                    }
                    for c in r_res.candidates
                ]
                if r_mode == "HIBRIDA" and r_res.query_text and emb_idx is not None:
                    recorded_calls.append(
                        _log_model_call(
                            session,
                            run_id=run.id,
                            record_id=rid,
                            config_key=ck,
                            call_kind="EMBEDDING_KUERI",
                            attempt=1,
                            sample_index=None,
                            adapter_kind=(
                                "EMBEDDING_SIMULASI" if emb_idx.is_simulated else "EMBEDDING_LOKAL"
                            ),
                            adapter_name=emb_idx.embedding_model_name or "-",
                            model_version=emb_idx.embedding_model_version or "-",
                            params={"vector_backend": vb, "dim": emb_idx.params.get("dim")},
                            status="BERHASIL",
                            duration_ms=r_dur,
                            tokens_in=None,
                            tokens_out=None,
                            token_null_reason="embedding tidak menggunakan token LLM",
                            tariffs=tariffs,
                        )
                    )

            # Pemanggilan model (kecuali B0).
            raw_output: str | None = None
            raw_mask_counts: dict[str, int] = {}
            violations: list[str] = []
            pred_class: str | None = None
            pred_major: str | None = None
            output_status: str | None = None
            is_abstain = False
            is_hallucination = False

            if condition != "B0":
                tmpl = prompt_by_cond[condition]
                rendered = prompts.render_prompt(
                    tmpl,
                    condition=condition,
                    masked_payload=masked,
                    candidates=cand_dicts if condition != "B1" else None,
                    glossary_entries=glossary_entries if condition == "P2a" else None,
                    fewshot_examples=fewshot_examples if condition == "P2b" else None,
                )
                req_base: dict[str, Any] = {
                    "record_id": rid,
                    "condition": condition,
                    "prompt": rendered,
                    "candidates": cand_dicts if condition != "B1" else [],
                    "temperature": float(cfg["temperature"]),
                    "timeout_seconds": int(cfg["timeout_seconds"]),
                }
                resp = _invoke_with_retries(
                    session,
                    run_id=run.id,
                    config_key=ck,
                    adapter=adapter,
                    req_base=req_base,
                    call_kind="UTAMA",
                    sample_index=None,
                    max_retries=int(cfg["max_retries"]),
                    tariffs=tariffs,
                    collected_calls=recorded_calls,
                )
                if resp.status == "BERHASIL":
                    meta = req_base.pop("_last_call_meta")
                    checked_raw = masking.mask_raw_output(
                        resp.raw_text, owner_name=owner_name, business_name=business_name
                    )
                    raw_output = checked_raw.text
                    raw_mask_counts = checked_raw.counts
                    vres = validator.validate_output(
                        raw_output,
                        condition=condition,
                        kbli_groups=groups,
                        kbli_major_groups=majors,
                        candidate_codes=[c["code"] for c in cand_dicts]
                        if condition != "B1"
                        else None,
                    )
                    violations = vres.violations
                    pred_class = vres.predicted_class
                    pred_major = vres.predicted_major_group
                    output_status = vres.output_status
                    is_abstain = vres.is_abstain
                    is_hallucination = vres.is_hallucination
                    call_status = "DITOLAK_PEMERIKSAAN" if violations else "BERHASIL"
                    recorded_calls.append(
                        _log_model_call(
                            session,
                            run_id=run.id,
                            record_id=rid,
                            config_key=ck,
                            call_kind=meta["call_kind"],
                            attempt=meta["attempt"],
                            sample_index=None,
                            adapter_kind=adapter.kind,
                            adapter_name=adapter.name or "-",
                            model_version=adapter.model_version,
                            params=meta["params"],
                            status=call_status,
                            duration_ms=meta["duration_ms"],
                            tokens_in=resp.tokens_in,
                            tokens_out=resp.tokens_out,
                            token_null_reason=resp.token_null_reason,
                            tariffs=tariffs,
                        )
                    )

                # Ulangan (temperatur 0) & sampel konsistensi (temperatur > 0), tanpa cache.
                for extra_kind, count, temp in (
                    ("ULANGAN", int(cfg["repeats"]), float(cfg["temperature"])),
                    (
                        "SAMPEL_KONSISTENSI",
                        int(cfg["consistency_samples"]),
                        float(cfg["sample_temperature"] or cfg["temperature"]),
                    ),
                ):
                    for s_idx in range(1, count + 1):
                        extra_base = {
                            **req_base,
                            "temperature": temp,
                        }
                        extra_base.pop("_last_call_meta", None)
                        extra_resp = _invoke_with_retries(
                            session,
                            run_id=run.id,
                            config_key=ck,
                            adapter=adapter,
                            req_base=extra_base,
                            call_kind=extra_kind,
                            sample_index=s_idx,
                            max_retries=int(cfg["max_retries"]),
                            tariffs=tariffs,
                            collected_calls=recorded_calls,
                        )
                        if extra_resp.status == "BERHASIL":
                            emeta = extra_base.pop("_last_call_meta")
                            echecked = masking.mask_raw_output(
                                extra_resp.raw_text,
                                owner_name=owner_name,
                                business_name=business_name,
                            )
                            evres = validator.validate_output(
                                echecked.text,
                                condition=condition,
                                kbli_groups=groups,
                                kbli_major_groups=majors,
                                candidate_codes=[c["code"] for c in cand_dicts]
                                if condition != "B1"
                                else None,
                            )
                            recorded_calls.append(
                                _log_model_call(
                                    session,
                                    run_id=run.id,
                                    record_id=rid,
                                    config_key=ck,
                                    call_kind=emeta["call_kind"],
                                    attempt=emeta["attempt"],
                                    sample_index=s_idx,
                                    adapter_kind=adapter.kind,
                                    adapter_name=adapter.name or "-",
                                    model_version=adapter.model_version,
                                    params=emeta["params"],
                                    status="DITOLAK_PEMERIKSAAN"
                                    if evres.violations
                                    else "BERHASIL",
                                    duration_ms=emeta["duration_ms"],
                                    tokens_in=extra_resp.tokens_in,
                                    tokens_out=extra_resp.tokens_out,
                                    token_null_reason=extra_resp.token_null_reason,
                                    tariffs=tariffs,
                                )
                            )

            row_obj = BenchmarkRecordResult(
                id=uuid.uuid4(),
                run_id=run.id,
                config_key=ck,
                record_id=rid,
                payload=masked.payload,
                masking_counts=masked.counts,
                retrieval_status=retrieval_status,
                candidates=cand_dicts,
                raw_output=raw_output,
                raw_output_masking_counts=raw_mask_counts,
                violations=violations,
                predicted_class=pred_class,
                predicted_major_group=pred_major,
                output_status=output_status,
                is_abstain=is_abstain,
                label_major_group=rec.get("label_golongan_pokok"),
                label_class=rec.get("label_kelompok"),
                exclusion_reason=exclusion_reason,
            )
            session.add(row_obj)
            recorded_results.append(
                {
                    "config_key": ck,
                    "record_id": rid,
                    "candidates": cand_dicts,
                    "violations": violations,
                    "predicted_class": pred_class,
                    "predicted_major_group": pred_major,
                    "is_abstain": is_abstain,
                    "is_hallucination": is_hallucination,
                    "label_major_group": rec.get("label_golongan_pokok"),
                    "label_class": rec.get("label_kelompok"),
                    "exclusion_reason": exclusion_reason,
                }
            )
            run.progress_done += 1
            session.commit()

    run.summary = metrics.compute_summary(
        recorded_results,
        recorded_calls,
        configs=expanded,
        labels_available=bool(manifest_row.labels_available),
    )
    run.status = "SELESAI"
    run.finished_at = _now()
    session.commit()
    log_event("benchmark_run_finished", run_id=run.id, status=run.status, done=run.progress_done)


def process_next_run(
    session_factory: Callable[[], Session],
    *,
    settings: Settings | None = None,
) -> uuid.UUID | None:
    """Ambil dan proses satu run `ANTRE` tertua secara sinkron (dapat dipanggil worker atau uji)."""
    settings = settings or get_settings()
    session = session_factory()
    run_id: uuid.UUID | None = None
    try:
        run = session.scalar(
            select(BenchmarkRun)
            .where(BenchmarkRun.status == "ANTRE")
            .order_by(BenchmarkRun.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if run is None:
            session.rollback()
            return None
        run_id = run.id
        run.status = "BERJALAN"
        run.started_at = _now()
        session.commit()
        log_event("benchmark_run_started", run_id=run_id, total=run.progress_total)

        _execute_run(session, run, settings)
        return run_id
    except Exception as exc:
        session.rollback()
        if run_id is not None:
            failed = session.get(BenchmarkRun, run_id)
            if failed is not None and failed.status not in {"SELESAI", "GAGAL", "DITOLAK"}:
                failed.status = "GAGAL"
                failed.error_summary = f"Galat internal saat memproses run ({type(exc).__name__})."
                failed.finished_at = _now()
                session.commit()
            log_event("benchmark_run_failed", run_id=run_id, error=type(exc).__name__)
        return run_id
    finally:
        session.close()
