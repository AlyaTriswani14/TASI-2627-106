"""Pemeriksaan awal mode research — bagian kamus (fitur 003 T038; FR-005, SC-009, kontrak §3.4).

Diperluas di Fase 5 (retrieval) dan Fase 6 (manifest, adapter, aturan dinas).
"""

from types import SimpleNamespace

import pytest

from app.services.standardization import research_guard


def _version(status: str) -> SimpleNamespace:
    return SimpleNamespace(pdf_match_status=status)


def test_research_rejects_unmatched_dictionary() -> None:
    reasons = research_guard.check_kbli_version("research", _version("BELUM_DICOCOKKAN"))
    assert [r["code"] for r in reasons] == ["KAMUS_BELUM_DICOCOKKAN"]
    assert set(reasons[0]) == {"code", "message"}
    assert reasons[0]["message"]


def test_research_rejects_missing_dictionary() -> None:
    reasons = research_guard.check_kbli_version("research", None)
    assert [r["code"] for r in reasons] == ["KAMUS_BELUM_DICOCOKKAN"]


def test_research_accepts_matched_dictionary() -> None:
    assert research_guard.check_kbli_version("research", _version("DICOCOKKAN")) == []


@pytest.mark.parametrize("mode", ["demo", "development"])
@pytest.mark.parametrize("status", ["BELUM_DICOCOKKAN", "DICOCOKKAN"])
def test_other_modes_never_reject(mode: str, status: str) -> None:
    assert research_guard.check_kbli_version(mode, _version(status)) == []


# --- Fase 5 (T071): pemeriksaan retrieval (kontrak §3.4; R1, R8; FR-021, FR-022, SC-009) ---

VERSION_ID = "11111111-1111-1111-1111-111111111111"
OTHER_VERSION_ID = "22222222-2222-2222-2222-222222222222"


def _index(kind: str, *, simulated: bool = False, version: str = VERSION_ID) -> SimpleNamespace:
    return SimpleNamespace(kind=kind, kbli_version_id=version, is_simulated=simulated)


def _retrieval(
    mode: str,
    conditions: list[str],
    *,
    retrieval_mode: str = "HIBRIDA",
    simulated: bool = True,
    backend: str = "python",
    bm25=...,
    emb=...,
) -> list[str]:
    reasons = research_guard.check_retrieval(
        mode,
        conditions=conditions,
        retrieval_mode=retrieval_mode,
        kbli_version_id=VERSION_ID,
        bm25_index=_index("BM25") if bm25 is ... else bm25,
        embedding_index=_index("EMBEDDING", simulated=simulated) if emb is ... else emb,
        vector_backend=backend,
    )
    assert all(set(r) == {"code", "message"} and r["message"] for r in reasons)
    return [r["code"] for r in reasons]


def test_research_hybrid_p1_with_simulated_embedding_and_python_backend() -> None:
    assert _retrieval("research", ["B0", "P1"]) == [
        "EMBEDDING_SIMULASI_RESEARCH",
        "VECTOR_BACKEND_RESEARCH",
    ]


@pytest.mark.parametrize("condition", ["P1", "P2a", "P2b"])
def test_research_simulated_embedding_rejected_for_each_retrieval_condition(condition) -> None:
    codes = _retrieval("research", [condition], backend="pgvector")
    assert codes == ["EMBEDDING_SIMULASI_RESEARCH"]


def test_research_real_embedding_with_pgvector_accepted() -> None:
    assert _retrieval("research", ["P1", "P2a"], simulated=False, backend="pgvector") == []


def test_research_python_backend_alone_rejected() -> None:
    assert _retrieval("research", ["P2b"], simulated=False) == ["VECTOR_BACKEND_RESEARCH"]


@pytest.mark.parametrize("conditions", [["B0"], ["B1"], ["B0", "B1"]])
def test_research_b0_b1_only_not_hit_by_embedding_or_backend(conditions) -> None:
    codes = _retrieval("research", conditions, simulated=True, backend="python")
    assert "EMBEDDING_SIMULASI_RESEARCH" not in codes
    assert "VECTOR_BACKEND_RESEARCH" not in codes
    assert codes == []


def test_research_bm25_only_rejected_for_non_b0() -> None:
    codes = _retrieval("research", ["B0", "P1"], retrieval_mode="BM25_SAJA", emb=None)
    assert codes == ["BM25_SAJA_RESEARCH"]


def test_research_bm25_only_b0_still_valid() -> None:
    assert _retrieval("research", ["B0"], retrieval_mode="BM25_SAJA", emb=None) == []


@pytest.mark.parametrize("mode", ["demo", "development"])
def test_other_modes_accept_simulation_bm25_only_and_python(mode: str) -> None:
    assert _retrieval(mode, ["B0", "P1", "P2a"]) == []
    assert _retrieval(mode, ["P1"], retrieval_mode="BM25_SAJA", emb=None) == []


@pytest.mark.parametrize("mode", ["demo", "development", "research"])
def test_unpaired_bm25_index_rejected_in_every_mode(mode: str) -> None:
    other = _index("BM25", version=OTHER_VERSION_ID)
    codes = _retrieval(mode, ["B0"], bm25=other)
    assert codes == ["INDEKS_TIDAK_SEPASANG"]


def test_unpaired_or_missing_embedding_index_rejected_for_hybrid_retrieval_conditions() -> None:
    other = _index("EMBEDDING", simulated=True, version=OTHER_VERSION_ID)
    assert _retrieval("development", ["P1"], emb=other) == ["INDEKS_TIDAK_SEPASANG"]
    assert _retrieval("development", ["P1"], emb=None) == ["INDEKS_TIDAK_SEPASANG"]
    assert _retrieval("development", ["P1"], bm25=None) == ["INDEKS_TIDAK_SEPASANG"]


def test_b1_only_needs_no_index() -> None:
    assert _retrieval("research", ["B1"], bm25=None, emb=None) == []


def test_b0_only_ignores_embedding_index_pairing() -> None:
    other = _index("EMBEDDING", simulated=True, version=OTHER_VERSION_ID)
    assert _retrieval("development", ["B0"], emb=other) == []


# --- Fase 6 (T092): manifest, adapter, aturan dinas, dan P2b (kontrak §3.4) ----------------------


def test_manifest_changed_and_test_id_rejected_in_all_modes() -> None:
    for mode in ("demo", "development", "research"):
        reasons = research_guard.check_manifest_run(
            mode,
            checksum_matched=False,
            has_test_overlap_or_invalid_split=True,
            dataset_label="GOLD_STANDARD",
            record_count=100,
            active_test_list_label="RESMI",
        )
        codes = [r["code"] for r in reasons]
        assert "MANIFEST_BERUBAH" in codes
        assert "MANIFEST_ID_UJI" in codes
        assert all("DEV-" not in r["message"] and "keripik" not in r["message"] for r in reasons)


def test_research_manifest_and_test_list_checks() -> None:
    reasons = research_guard.check_manifest_run(
        "research",
        checksum_matched=True,
        has_test_overlap_or_invalid_split=False,
        dataset_label="SINTETIS",
        record_count=10,
        active_test_list_label=None,
    )
    assert [r["code"] for r in reasons] == [
        "DATASET_SINTETIS_RESEARCH",
        "JUMLAH_MANIFEST_BUKAN_100",
        "DAFTAR_ID_UJI_TIDAK_ADA",
    ]

    reasons_syn_list = research_guard.check_manifest_run(
        "research",
        checksum_matched=True,
        has_test_overlap_or_invalid_split=False,
        dataset_label="GOLD_STANDARD",
        record_count=100,
        active_test_list_label="SINTETIS",
    )
    assert [r["code"] for r in reasons_syn_list] == ["DAFTAR_ID_UJI_SINTETIS_RESEARCH"]


def test_demo_and_development_do_not_reject_missing_test_list_or_count_not_100() -> None:
    for mode in ("demo", "development"):
        reasons = research_guard.check_manifest_run(
            mode,
            checksum_matched=True,
            has_test_overlap_or_invalid_split=False,
            dataset_label="SINTETIS",
            record_count=10,
            active_test_list_label=None,
        )
        assert reasons == []


def test_adapter_checks_collect_simulation_and_not_ready() -> None:
    r1 = research_guard.check_adapter(
        "research",
        conditions=["P1"],
        adapter_kind="SIMULASI",
        adapter_status="SIAP",
    )
    assert [r["code"] for r in r1] == ["ADAPTER_SIMULASI_RESEARCH"]

    r2 = research_guard.check_adapter(
        "demo",
        conditions=["B1"],
        adapter_kind="OPEN_WEIGHT_LOKAL",
        adapter_status="TIDAK_DIKONFIGURASI",
    )
    assert [r["code"] for r in r2] == ["ADAPTER_TIDAK_SIAP"]

    # B0 saja tidak memakai adapter LLM.
    assert (
        research_guard.check_adapter(
            "research",
            conditions=["B0"],
            adapter_kind="SIMULASI",
            adapter_status="TIDAK_DIKONFIGURASI",
        )
        == []
    )


def test_dinas_glossary_and_fewshot_checks() -> None:
    g1 = research_guard.check_dinas_glossary(
        "demo",
        conditions=["P2a"],
        glossary_source="AKTIF",
        glossary_status="MENUNGGU_DOKUMEN_DINAS",
    )
    assert [r["code"] for r in g1] == ["GLOSARIUM_MENUNGGU_DOKUMEN_DINAS"]

    g2 = research_guard.check_dinas_glossary(
        "demo",
        conditions=["P2a"],
        glossary_source="FIXTURE",
        glossary_status="MENUNGGU_DOKUMEN_DINAS",
    )
    assert [r["code"] for r in g2] == ["FIXTURE_GLOSARIUM_BUKAN_DEVELOPMENT"]

    g3 = research_guard.check_dinas_glossary(
        "development",
        conditions=["P2a"],
        glossary_source="FIXTURE",
        glossary_status="MENUNGGU_DOKUMEN_DINAS",
    )
    assert g3 == []

    f1 = research_guard.check_fewshot(conditions=["P2b"], fewshot_count=5, eligible_count=4)
    assert [r["code"] for r in f1] == ["CONTOH_P2B_TIDAK_CUKUP"]
    assert research_guard.check_fewshot(conditions=["P2b"], fewshot_count=5, eligible_count=5) == []
