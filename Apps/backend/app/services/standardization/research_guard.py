"""Pemeriksaan awal mode research & prasyarat run (fitur 003 T043/T083/T108; FR-005, SC-009).

Setiap fungsi mengembalikan daftar alasan `{code, message}`; daftar kosong berarti tidak menolak.
Runner menggabungkan semua alasan sehingga run `DITOLAK` memuat seluruhnya sekaligus.
Pesan tidak pernah memuat teks record, konteks nama, atau kredensial.
"""

from collections.abc import Sequence
from typing import Protocol

RESEARCH_MODE = "research"

MESSAGES: dict[str, str] = {
    "KAMUS_BELUM_DICOCOKKAN": (
        "Mode penelitian menolak kamus KBLI yang belum dicocokkan dengan PDF resmi oleh "
        "pemeriksa manusia."
    ),
    "INDEKS_TIDAK_SEPASANG": (
        "Indeks retrieval tidak tersedia atau versi kamusnya berbeda dengan versi kamus run."
    ),
    "EMBEDDING_SIMULASI_RESEARCH": (
        "Mode penelitian menolak embedding simulasi untuk kondisi P1/P2a/P2b dengan retrieval "
        "hibrida."
    ),
    "BM25_SAJA_RESEARCH": ("Mode penelitian menolak retrieval BM25 saja untuk kondisi selain B0."),
    "VECTOR_BACKEND_RESEARCH": (
        "Mode penelitian mensyaratkan pencarian vektor pgvector untuk kondisi P1/P2a/P2b dengan "
        "retrieval hibrida; cadangan Python ditolak."
    ),
    # Fase 6 (T108; kontrak §3.4).
    "MANIFEST_BERUBAH": (
        "Berkas manifest tidak ditemukan atau checksum-nya berubah sejak pendaftaran; "
        "daftarkan ulang."
    ),
    "MANIFEST_ID_UJI": (
        "Manifest memuat split selain pengembangan, ID ganda, atau ID yang tercantum di "
        "daftar ID uji aktif."
    ),
    "ADAPTER_SIMULASI_RESEARCH": ("Mode penelitian menolak adapter simulasi."),
    "DATASET_SINTETIS_RESEARCH": (
        "Mode penelitian menolak manifest pengembangan berlabel SINTETIS."
    ),
    "DAFTAR_ID_UJI_TIDAK_ADA": (
        "Mode penelitian mewajibkan daftar ID uji aktif sebelum run dijalankan."
    ),
    "DAFTAR_ID_UJI_SINTETIS_RESEARCH": (
        "Mode penelitian menolak daftar ID uji aktif berlabel SINTETIS."
    ),
    "ADAPTER_TIDAK_SIAP": (
        "Adapter model yang dipilih belum dikonfigurasi atau belum siap dipanggil."
    ),
    "GLOSARIUM_MENUNGGU_DOKUMEN_DINAS": (
        "Glosarium P2a masih kosong dan berstatus menunggu dokumen dinas."
    ),
    "FIXTURE_GLOSARIUM_BUKAN_DEVELOPMENT": (
        "Fixture glosarium uji hanya diizinkan pada mode development."
    ),
    "JUMLAH_MANIFEST_BUKAN_100": (
        "Mode penelitian mewajibkan manifest pengembangan berjumlah tepat 100 record."
    ),
    "CONTOH_P2B_TIDAK_CUKUP": (
        "Jumlah record berlabel memadai pada manifest tidak mencukupi untuk contoh few-shot P2b."
    ),
}

# B0 = BM25 saja menurut definisinya; B1 = tanpa retrieval; P1/P2a/P2b = retrieval + model.
BM25_CONDITIONS = frozenset({"B0", "P1", "P2a", "P2b"})
HYBRID_CONDITIONS = frozenset({"P1", "P2a", "P2b"})
LLM_CONDITIONS = frozenset({"B1", "P1", "P2a", "P2b"})


class _KbliVersion(Protocol):
    pdf_match_status: str | None


class _Index(Protocol):
    kind: str
    kbli_version_id: object
    is_simulated: bool


def reason(code: str) -> dict[str, str]:
    return {"code": code, "message": MESSAGES[code]}


def check_kbli_version(mode: str, version: _KbliVersion | None) -> list[dict[str, str]]:
    """Mode research menolak kamus `BELUM_DICOCOKKAN`; kamus yang belum dimuat diperlakukan sama."""
    if mode != RESEARCH_MODE:
        return []
    if version is None or version.pdf_match_status != "DICOCOKKAN":
        return [reason("KAMUS_BELUM_DICOCOKKAN")]
    return []


def check_retrieval(
    mode: str,
    *,
    conditions: Sequence[str],
    retrieval_mode: str,
    kbli_version_id: object,
    bm25_index: _Index | None,
    embedding_index: _Index | None,
    vector_backend: str | None,
) -> list[dict[str, str]]:
    """Pemeriksaan retrieval sebelum run (kontrak §3.4; R1, R8; FR-021, FR-022)."""
    grid = set(conditions)
    uses_bm25 = bool(grid & BM25_CONDITIONS)
    hybrid = bool(grid & HYBRID_CONDITIONS) and retrieval_mode == "HIBRIDA"

    def paired(index: _Index | None, kind: str) -> bool:
        return (
            index is not None
            and index.kind == kind
            and str(index.kbli_version_id) == str(kbli_version_id)
        )

    reasons: list[dict[str, str]] = []
    if (uses_bm25 and not paired(bm25_index, "BM25")) or (
        hybrid and not paired(embedding_index, "EMBEDDING")
    ):
        reasons.append(reason("INDEKS_TIDAK_SEPASANG"))
    if mode != RESEARCH_MODE:
        return reasons
    if hybrid and embedding_index is not None and embedding_index.is_simulated:
        reasons.append(reason("EMBEDDING_SIMULASI_RESEARCH"))
    if retrieval_mode == "BM25_SAJA" and grid & HYBRID_CONDITIONS:
        reasons.append(reason("BM25_SAJA_RESEARCH"))
    if hybrid and vector_backend != "pgvector":
        reasons.append(reason("VECTOR_BACKEND_RESEARCH"))
    return reasons


def check_manifest_run(
    mode: str,
    *,
    checksum_matched: bool,
    has_test_overlap_or_invalid_split: bool,
    dataset_label: str,
    record_count: int,
    active_test_list_label: str | None,
) -> list[dict[str, str]]:
    """Pemeriksaan manifest pengembangan & daftar ID uji aktif saat run dibuat."""
    reasons: list[dict[str, str]] = []
    if not checksum_matched:
        reasons.append(reason("MANIFEST_BERUBAH"))
    if has_test_overlap_or_invalid_split:
        reasons.append(reason("MANIFEST_ID_UJI"))
    if mode != RESEARCH_MODE:
        return reasons
    if dataset_label == "SINTETIS":
        reasons.append(reason("DATASET_SINTETIS_RESEARCH"))
    if record_count != 100:
        reasons.append(reason("JUMLAH_MANIFEST_BUKAN_100"))
    if active_test_list_label is None:
        reasons.append(reason("DAFTAR_ID_UJI_TIDAK_ADA"))
    elif active_test_list_label == "SINTETIS":
        reasons.append(reason("DAFTAR_ID_UJI_SINTETIS_RESEARCH"))
    return reasons


def check_adapter(
    mode: str,
    *,
    conditions: Sequence[str],
    adapter_kind: str,
    adapter_status: str,
) -> list[dict[str, str]]:
    """Pemeriksaan kesiapan adapter dan penolakan simulasi pada mode research."""
    if not (set(conditions) & LLM_CONDITIONS):
        return []
    reasons: list[dict[str, str]] = []
    if mode == RESEARCH_MODE and adapter_kind == "SIMULASI":
        reasons.append(reason("ADAPTER_SIMULASI_RESEARCH"))
    if adapter_status != "SIAP":
        reasons.append(reason("ADAPTER_TIDAK_SIAP"))
    return reasons


def check_dinas_glossary(
    mode: str,
    *,
    conditions: Sequence[str],
    glossary_source: str,
    glossary_status: str,
) -> list[dict[str, str]]:
    """Pemeriksaan glosarium P2a (status menunggu dokumen dinas / fixture development)."""
    reasons: list[dict[str, str]] = []
    if glossary_source == "FIXTURE" and mode != "development":
        reasons.append(reason("FIXTURE_GLOSARIUM_BUKAN_DEVELOPMENT"))
    if "P2a" in conditions and glossary_source == "AKTIF" and glossary_status != "TERISI":
        reasons.append(reason("GLOSARIUM_MENUNGGU_DOKUMEN_DINAS"))
    return reasons


def check_fewshot(
    *,
    conditions: Sequence[str],
    fewshot_count: int | None,
    eligible_count: int,
) -> list[dict[str, str]]:
    if "P2b" not in conditions:
        return []
    if fewshot_count is None or eligible_count < fewshot_count:
        return [reason("CONTOH_P2B_TIDAK_CUKUP")]
    return []
