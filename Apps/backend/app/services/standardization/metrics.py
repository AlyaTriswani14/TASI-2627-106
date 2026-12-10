"""Perhitungan metrik benchmark pengembangan (fitur 003 T107; R16, KT-141; FR-031–FR-032).

Menghitung Recall@k dan Acc@1 golongan pokok, Acc@1 lima digit terpisah, himpunan evaluasi
bersama, kegagalan per jenis, abstain, halusinasi, latensi median/p95 (*nearest-rank*), total token
dan biaya (null bila ada yang tidak diketahui), serta penanda aturan seleksi tanpa pemenang.
"""

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

SELECTION_THRESHOLD = 0.90
SELECTION_RULE_TEXT = "k terkecil dengan Recall@k golongan pokok ≥ 0,90"
EXCLUSION_REASONS = ("INFORMASI_TIDAK_MEMADAI", "CONTOH_P2B", "TANPA_LABEL")


def build_config_key(condition: str, k: int | None, fusion_method: str | None) -> str:
    if condition == "B1" or k is None:
        return condition
    return f"{condition}|k={k}|{fusion_method}"


def nearest_rank_percentile(values: Sequence[int | float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, math.ceil((percentile / 100.0) * len(ordered)) - 1)
    return ordered[idx]


def compute_evaluation_set(
    records: Sequence[Mapping[str, Any]],
    *,
    example_ids: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
    excluded = {r: 0 for r in EXCLUSION_REASONS}
    effective = 0
    for rec in records:
        rid = str(rec.get("record_id", ""))
        reason = rec.get("exclusion_reason")
        if reason is None:
            if rid in example_ids:
                reason = "CONTOH_P2B"
            elif rec.get("informasi_tidak_memadai"):
                reason = "INFORMASI_TIDAK_MEMADAI"
            elif rec.get("label_golongan_pokok") is None and rec.get("label_major_group") is None:
                reason = "TANPA_LABEL"
        if reason in excluded:
            excluded[reason] += 1
        else:
            effective += 1
    return {
        "n_total": len(records),
        "n_excluded": excluded,
        "n_effective": effective,
    }


def _metric_unavailable(labels_available: bool) -> dict[str, Any]:
    status = "LABEL_BELUM_TERSEDIA" if not labels_available else "BELUM_TERSEDIA"
    return {"status": status, "n": 0}


def _tokens_summary(llm_calls: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not llm_calls:
        return {"in": None, "out": None, "null_reason": "tidak ada pemanggilan model"}
    for call in llm_calls:
        if call.get("tokens_in") is None or call.get("tokens_out") is None:
            return {
                "in": None,
                "out": None,
                "null_reason": call.get("token_null_reason") or "tidak dilaporkan adapter",
            }
    return {
        "in": sum(int(c["tokens_in"]) for c in llm_calls),
        "out": sum(int(c["tokens_out"]) for c in llm_calls),
        "null_reason": None,
    }


def _cost_summary(llm_calls: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not llm_calls:
        return {"value": None, "null_reason": "tidak ada pemanggilan model"}
    for call in llm_calls:
        if call.get("cost") is None:
            return {
                "value": None,
                "null_reason": call.get("cost_null_reason") or "tarif bertanggal belum tersedia",
            }
    total = sum((Decimal(str(c["cost"])) for c in llm_calls), Decimal("0"))
    return {"value": float(total), "null_reason": None}


def compute_summary(
    record_results: Sequence[Mapping[str, Any]],
    model_calls: Sequence[Mapping[str, Any]],
    *,
    configs: Sequence[Mapping[str, Any]],
    labels_available: bool,
) -> dict[str, Any]:
    by_cfg_records: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in record_results:
        by_cfg_records[str(row["config_key"])].append(row)

    by_cfg_calls: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for call in model_calls:
        if call.get("config_key") is not None:
            by_cfg_calls[str(call["config_key"])].append(call)

    # Himpunan evaluasi bersama diambil dari konfigurasi pertama (identik untuk semua konfigurasi).
    first_key = str(configs[0]["config_key"]) if configs else ""
    base_records = by_cfg_records.get(first_key, [])
    evaluation_set = compute_evaluation_set(base_records)
    n_effective = evaluation_set["n_effective"]

    config_summaries: list[dict[str, Any]] = []
    # Kelompokkan (condition, fusion) untuk menandai k terkecil yang memenuhi Recall@k >= 0.90.
    eligible_for_selection: dict[tuple[str, str | None], list[tuple[int, str]]] = defaultdict(list)

    for cfg in configs:
        ck = str(cfg["config_key"])
        condition = str(cfg["condition"])
        k_val = cfg.get("k")
        fusion = cfg.get("fusion")
        rows = by_cfg_records.get(ck, [])
        calls = by_cfg_calls.get(ck, [])

        effective_rows = [r for r in rows if r.get("exclusion_reason") is None]
        n_eff = len(effective_rows) if rows else n_effective

        failures: Counter[str] = Counter()
        abstain_count = 0
        hallucination_count = 0
        parse_failures = 0

        for r in rows:
            for v in r.get("violations") or []:
                failures[str(v)] += 1
            if r.get("is_abstain"):
                abstain_count += 1
            if "JSON_TIDAK_VALID" in (r.get("violations") or []):
                parse_failures += 1
            if r.get("is_hallucination") or "KODE_TIDAK_ADA_DI_KAMUS" in (
                r.get("violations") or []
            ):
                hallucination_count += 1

        if not labels_available or n_eff == 0:
            recall_obj = _metric_unavailable(labels_available)
            acc1_major_obj = _metric_unavailable(labels_available)
            acc1_class_obj = _metric_unavailable(labels_available)
        else:
            if condition == "B1":
                recall_obj = {"status": "BELUM_TERSEDIA", "n": 0}
            else:
                recall_hits = sum(
                    1
                    for r in effective_rows
                    if any(
                        (c.get("major_group") or str(c.get("code", ""))[:2])
                        == r.get("label_major_group")
                        for c in (r.get("candidates") or [])
                    )
                )
                recall_val = recall_hits / n_eff
                recall_obj = {"value": recall_val, "n": n_eff}
                if recall_val >= SELECTION_THRESHOLD and k_val is not None:
                    eligible_for_selection[(condition, fusion)].append((int(k_val), ck))

            if condition == "B0":
                major_hits = sum(
                    1
                    for r in effective_rows
                    if (r.get("candidates") or [])
                    and (
                        r["candidates"][0].get("major_group")
                        or str(r["candidates"][0].get("code", ""))[:2]
                    )
                    == r.get("label_major_group")
                )
            else:
                major_hits = sum(
                    1
                    for r in effective_rows
                    if not r.get("is_abstain")
                    and not (r.get("violations") or [])
                    and r.get("predicted_major_group") is not None
                    and r.get("predicted_major_group") == r.get("label_major_group")
                )
            acc1_major_obj = {"value": major_hits / n_eff, "n": n_eff}

            class_rows = [r for r in effective_rows if r.get("label_class") is not None]
            if not class_rows:
                acc1_class_obj = {"status": "LABEL_BELUM_TERSEDIA", "n": 0}
            else:
                if condition == "B0":
                    class_hits = sum(
                        1
                        for r in class_rows
                        if (r.get("candidates") or [])
                        and str(r["candidates"][0].get("code", "")) == r.get("label_class")
                    )
                else:
                    class_hits = sum(
                        1
                        for r in class_rows
                        if not r.get("is_abstain")
                        and not (r.get("violations") or [])
                        and r.get("predicted_class") is not None
                        and r.get("predicted_class") == r.get("label_class")
                    )
                acc1_class_obj = {"value": class_hits / len(class_rows), "n": len(class_rows)}

        llm_calls = [c for c in calls if c.get("call_kind") != "EMBEDDING_KUERI"]
        primary_calls = [c for c in llm_calls if c.get("call_kind") == "UTAMA"]
        if not primary_calls:
            hallucination_obj = {"value": None, "status": "BELUM_TERSEDIA", "n": 0}
            latency_obj = {"median": None, "p95": None, "n": 0}
        else:
            hallucination_obj = {
                "value": hallucination_count / len(primary_calls),
                "n": len(primary_calls),
                "parse_failures": parse_failures,
            }
            durations = [int(c["duration_ms"]) for c in primary_calls]
            latency_obj = {
                "median": float(statistics.median(durations)),
                "p95": nearest_rank_percentile(durations, 95),
                "n": len(durations),
            }

        config_summaries.append(
            {
                "config_key": ck,
                "condition": condition,
                "k": k_val,
                "fusion": fusion,
                "recall_at_k_major": recall_obj,
                "acc1_major": acc1_major_obj,
                "acc1_class": acc1_class_obj,
                "failures": dict(sorted(failures.items())),
                "abstain": abstain_count,
                "hallucination": hallucination_obj,
                "latency_ms": latency_obj,
                "tokens": _tokens_summary(llm_calls),
                "cost": _cost_summary(llm_calls),
                "meets_selection_rule": False,
            }
        )

    marked_keys: list[str] = []
    for _group, candidates in eligible_for_selection.items():
        if candidates:
            _, smallest_ck = min(candidates, key=lambda pair: pair[0])
            marked_keys.append(smallest_ck)

    marked_set = set(marked_keys)
    for item in config_summaries:
        if item["config_key"] in marked_set:
            item["meets_selection_rule"] = True

    return {
        "evaluation_set": evaluation_set,
        "configs": config_summaries,
        "selection_rule": {
            "text": SELECTION_RULE_TEXT,
            "marked": marked_keys,
            "none_met": len(marked_keys) == 0,
        },
    }
