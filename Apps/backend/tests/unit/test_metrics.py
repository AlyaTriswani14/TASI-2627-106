"""Uji unit metrik benchmark pengembangan (fitur 003 T090; R16, FR-031–FR-032)."""

from decimal import Decimal

from app.services.standardization import metrics


def _record(
    config_key: str,
    record_id: str,
    *,
    label_major: str | None = "10",
    label_class: str | None = "10794",
    candidates: list[dict] | None = None,
    pred_major: str | None = None,
    pred_class: str | None = None,
    is_abstain: bool = False,
    violations: list[str] | None = None,
    exclusion_reason: str | None = None,
    is_hallucination: bool = False,
) -> dict:
    return {
        "config_key": config_key,
        "record_id": record_id,
        "label_major_group": label_major,
        "label_class": label_class,
        "candidates": candidates or [],
        "predicted_major_group": pred_major,
        "predicted_class": pred_class,
        "is_abstain": is_abstain,
        "violations": violations or [],
        "exclusion_reason": exclusion_reason,
        "is_hallucination": is_hallucination,
    }


def _call(
    config_key: str,
    record_id: str,
    *,
    call_kind: str = "UTAMA",
    duration_ms: int = 10,
    tokens_in: int | None = 100,
    tokens_out: int | None = 20,
    token_null_reason: str | None = None,
    cost: Decimal | None = None,
    cost_null_reason: str | None = "tarif bertanggal belum tersedia",
) -> dict:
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


def test_recall_acc1_abstain_failure_and_shared_evaluation_set() -> None:
    configs = [
        {"config_key": "B0|k=5|RRF", "condition": "B0", "k": 5, "fusion": "RRF"},
        {"config_key": "P1|k=5|RRF", "condition": "P1", "k": 5, "fusion": "RRF"},
    ]
    # 4 record: R1 efektif, R2 efektif (P1 abstain), R3 efektif (P1 gagal),
    # R4 eksklusi INFORMASI_TIDAK_MEMADAI, R5 eksklusi CONTOH_P2B. Penyebut efektif bersama = 3.
    cands_hit = [{"rank": 1, "code": "10794", "major_group": "10"}]
    cands_miss = [{"rank": 1, "code": "47111", "major_group": "47"}]
    cands_r2 = [
        {"rank": 1, "code": "47111", "major_group": "47"},
        {"rank": 2, "code": "10794", "major_group": "10"},
    ]

    results = [
        # B0: R1 hit top1 (major+class), R2 hit rank2 (recall ok, acc1 miss), R3 miss
        _record("B0|k=5|RRF", "R1", candidates=cands_hit),
        _record("B0|k=5|RRF", "R2", candidates=cands_r2),
        _record("B0|k=5|RRF", "R3", candidates=cands_miss),
        _record(
            "B0|k=5|RRF",
            "R4",
            label_major=None,
            label_class=None,
            exclusion_reason="INFORMASI_TIDAK_MEMADAI",
        ),
        _record("B0|k=5|RRF", "R5", candidates=cands_hit, exclusion_reason="CONTOH_P2B"),
        # P1: R1 benar, R2 abstain (salah di Acc@1), R3 gagal JSON_TIDAK_VALID (salah di Acc@1)
        _record("P1|k=5|RRF", "R1", candidates=cands_hit, pred_major="10", pred_class="10794"),
        _record("P1|k=5|RRF", "R2", candidates=cands_r2, is_abstain=True),
        _record("P1|k=5|RRF", "R3", candidates=cands_hit, violations=["JSON_TIDAK_VALID"]),
        _record(
            "P1|k=5|RRF",
            "R4",
            label_major=None,
            label_class=None,
            exclusion_reason="INFORMASI_TIDAK_MEMADAI",
        ),
        _record("P1|k=5|RRF", "R5", candidates=cands_hit, exclusion_reason="CONTOH_P2B"),
    ]
    calls = [
        _call("P1|k=5|RRF", "R1", duration_ms=10),
        _call("P1|k=5|RRF", "R2", duration_ms=20),
        _call("P1|k=5|RRF", "R3", duration_ms=30),
        _call("P1|k=5|RRF", "R4", duration_ms=40),
        _call("P1|k=5|RRF", "R5", duration_ms=50),
    ]

    summary = metrics.compute_summary(results, calls, configs=configs, labels_available=True)
    assert summary["evaluation_set"] == {
        "n_total": 5,
        "n_excluded": {"INFORMASI_TIDAK_MEMADAI": 1, "CONTOH_P2B": 1, "TANPA_LABEL": 0},
        "n_effective": 3,
    }
    by_key = {c["config_key"]: c for c in summary["configs"]}

    b0 = by_key["B0|k=5|RRF"]
    assert b0["recall_at_k_major"] == {"value": 2 / 3, "n": 3}
    assert b0["acc1_major"] == {"value": 1 / 3, "n": 3}
    assert b0["acc1_class"] == {"value": 1 / 3, "n": 3}

    p1 = by_key["P1|k=5|RRF"]
    assert p1["recall_at_k_major"] == {"value": 1.0, "n": 3}
    assert p1["acc1_major"] == {"value": 1 / 3, "n": 3}
    assert p1["acc1_class"] == {"value": 1 / 3, "n": 3}
    assert p1["abstain"] == 1
    assert p1["failures"] == {"JSON_TIDAK_VALID": 1}
    assert p1["meets_selection_rule"] is True


def test_hallucination_denominator_includes_all_primary_calls() -> None:
    configs = [{"config_key": "P1|k=5|RRF", "condition": "P1", "k": 5, "fusion": "RRF"}]
    # 4 pemanggilan UTAMA: 1 gagal parse, 1 kode di luar kamus (halusinasi), 2 sah -> 1/4 = 0.25.
    results = [
        _record("P1|k=5|RRF", "R1", pred_major="10", pred_class="10794"),
        _record("P1|k=5|RRF", "R2", violations=["JSON_TIDAK_VALID"]),
        _record("P1|k=5|RRF", "R3", violations=["KODE_TIDAK_ADA_DI_KAMUS"], is_hallucination=True),
        _record(
            "P1|k=5|RRF",
            "R4",
            pred_major="10",
            pred_class="10794",
            exclusion_reason="INFORMASI_TIDAK_MEMADAI",
        ),
    ]
    calls = [
        _call("P1|k=5|RRF", f"R{i}", call_kind="UTAMA", duration_ms=10 * i) for i in range(1, 5)
    ] + [
        # Ulangan tidak masuk penyebut halusinasi maupun latensi UTAMA.
        _call("P1|k=5|RRF", "R1", call_kind="ULANGAN", duration_ms=999),
    ]

    summary = metrics.compute_summary(results, calls, configs=configs, labels_available=True)
    p1 = summary["configs"][0]
    assert p1["hallucination"] == {"value": 0.25, "n": 4, "parse_failures": 1}


def test_nearest_rank_p95() -> None:
    # 20 nilai [1..20]: ceil(0.95 * 20) - 1 = 19 - 1 = indeks 18 -> nilai 19.
    assert metrics.nearest_rank_percentile(list(range(1, 21)), 95) == 19
    # 5 nilai [10, 20, 30, 40, 50]: ceil(0.95 * 5) - 1 = 5 - 1 = indeks 4 -> nilai 50.
    assert metrics.nearest_rank_percentile([50, 10, 40, 20, 30], 95) == 50
    assert metrics.nearest_rank_percentile([], 95) is None


def test_tokens_and_cost_null_if_any_unknown() -> None:
    configs = [{"config_key": "P1|k=5|RRF", "condition": "P1", "k": 5, "fusion": "RRF"}]
    results = [_record("P1|k=5|RRF", "R1"), _record("P1|k=5|RRF", "R2")]
    calls = [
        _call("P1|k=5|RRF", "R1", tokens_in=100, tokens_out=20),
        _call(
            "P1|k=5|RRF",
            "R2",
            tokens_in=None,
            tokens_out=None,
            token_null_reason="tidak dilaporkan adapter",
        ),
    ]
    summary = metrics.compute_summary(results, calls, configs=configs, labels_available=True)
    cfg = summary["configs"][0]
    assert cfg["tokens"] == {"in": None, "out": None, "null_reason": "tidak dilaporkan adapter"}
    assert cfg["cost"] == {"value": None, "null_reason": "tarif bertanggal belum tersedia"}

    # Bila semua token diketahui, jumlahkan.
    calls[1]["tokens_in"] = 50
    calls[1]["tokens_out"] = 10
    calls[1]["token_null_reason"] = None
    summary2 = metrics.compute_summary(results, calls, configs=configs, labels_available=True)
    assert summary2["configs"][0]["tokens"] == {"in": 150, "out": 30, "null_reason": None}


def test_missing_labels_or_zero_denominator_returns_status_not_number() -> None:
    configs = [{"config_key": "B0|k=5|RRF", "condition": "B0", "k": 5, "fusion": "RRF"}]
    results = [
        _record(
            "B0|k=5|RRF", "R1", label_major=None, label_class=None, exclusion_reason="TANPA_LABEL"
        ),
    ]
    summary = metrics.compute_summary(results, [], configs=configs, labels_available=False)
    cfg = summary["configs"][0]
    assert cfg["recall_at_k_major"] == {"status": "LABEL_BELUM_TERSEDIA", "n": 0}
    assert cfg["acc1_major"] == {"status": "LABEL_BELUM_TERSEDIA", "n": 0}
    assert cfg["acc1_class"] == {"status": "LABEL_BELUM_TERSEDIA", "n": 0}

    # Penyebut 0 karena semua INFORMASI_TIDAK_MEMADAI (label tersedia, tetapi efektif 0).
    results2 = [
        _record(
            "B0|k=5|RRF",
            "R1",
            label_major=None,
            label_class=None,
            exclusion_reason="INFORMASI_TIDAK_MEMADAI",
        ),
    ]
    summary2 = metrics.compute_summary(results2, [], configs=configs, labels_available=True)
    cfg2 = summary2["configs"][0]
    assert cfg2["recall_at_k_major"] == {"status": "BELUM_TERSEDIA", "n": 0}
    assert cfg2["acc1_major"] == {"status": "BELUM_TERSEDIA", "n": 0}


def test_selection_rule_marks_smallest_k_without_winner_key() -> None:
    configs = [
        {"config_key": "P1|k=5|RRF", "condition": "P1", "k": 5, "fusion": "RRF"},
        {"config_key": "P1|k=10|RRF", "condition": "P1", "k": 10, "fusion": "RRF"},
        {"config_key": "P1|k=20|RRF", "condition": "P1", "k": 20, "fusion": "RRF"},
    ]
    # 10 record: k=5 dapat 8/10 (0.80 < 0.90), k=10 dapat 9/10 (0.90), k=20 dapat 10/10 (1.00).
    # Aturan seleksi hanya menandai k=10, bukan k=20.
    results = []
    for i in range(1, 11):
        hit_at_5 = (
            [{"rank": 1, "code": "10794", "major_group": "10"}]
            if i <= 8
            else [{"rank": 1, "code": "47111", "major_group": "47"}]
        )
        hit_at_10 = (
            [{"rank": 1, "code": "10794", "major_group": "10"}]
            if i <= 9
            else [{"rank": 1, "code": "47111", "major_group": "47"}]
        )
        hit_at_20 = [{"rank": 1, "code": "10794", "major_group": "10"}]
        results.append(_record("P1|k=5|RRF", f"R{i}", candidates=hit_at_5))
        results.append(_record("P1|k=10|RRF", f"R{i}", candidates=hit_at_10))
        results.append(_record("P1|k=20|RRF", f"R{i}", candidates=hit_at_20))

    summary = metrics.compute_summary(results, [], configs=configs, labels_available=True)
    assert "winner" not in summary and "pemenang" not in summary
    assert "pemenang" not in str(summary).lower()
    assert summary["selection_rule"]["marked"] == ["P1|k=10|RRF"]
    assert summary["selection_rule"]["none_met"] is False
    flags = {c["config_key"]: c["meets_selection_rule"] for c in summary["configs"]}
    assert flags == {"P1|k=5|RRF": False, "P1|k=10|RRF": True, "P1|k=20|RRF": False}

    # Jika tidak ada yang memenuhi 0.90 -> none_met = True.
    low_results = [
        _record(
            "P1|k=5|RRF", f"R{i}", candidates=[{"rank": 1, "code": "47111", "major_group": "47"}]
        )
        for i in range(1, 6)
    ]
    none_summary = metrics.compute_summary(
        low_results,
        [],
        configs=[configs[0]],
        labels_available=True,
    )
    assert none_summary["selection_rule"]["marked"] == []
    assert none_summary["selection_rule"]["none_met"] is True
