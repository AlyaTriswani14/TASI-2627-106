"""Katalog tertutup kode temuan impor dan penentu status baris (research R6; data-model 002 §4).

Pesan ditetapkan aplikasi dari kode, tidak pernah dari nilai sel (FR-006, Prinsip I). Nilai sumber
ditampilkan terpisah kepada staf melalui `source` pada baris pratinjau.
"""

from dataclasses import dataclass

MASALAH = "MASALAH"
TEMUAN = "TEMUAN"


@dataclass(frozen=True)
class Finding:
    severity: str
    message: str


FINDINGS: dict[str, Finding] = {
    # Bermasalah: baris tidak dapat diimpor sebelum diperbaiki atau dikecualikan.
    "WILAYAH_TIDAK_DITEMUKAN": Finding(
        MASALAH, "Pasangan desa dan kecamatan tidak ditemukan pada referensi wilayah."
    ),
    "WILAYAH_TIDAK_COCOK": Finding(MASALAH, "Desa tidak berada di kecamatan yang tertulis."),
    "MODAL_AMBIGU": Finding(
        MASALAH, "Modal ambigu; isi nilai koreksi, impor dengan modal kosong, atau kecualikan."
    ),
    "MODAL_NEGATIF": Finding(MASALAH, "Modal bernilai negatif."),
    "MODAL_BUKAN_ANGKA": Finding(MASALAH, "Modal bukan angka."),
    "RUMUS_TANPA_NILAI": Finding(
        MASALAH, "Sel berisi rumus tanpa nilai hasil yang tersimpan di berkas."
    ),
    "NAMA_DAN_JENIS_KOSONG": Finding(MASALAH, "Nama pengusaha dan jenis usaha keduanya kosong."),
    "DUPLIKAT_BELUM_DIPUTUSKAN": Finding(
        MASALAH, "Kemungkinan duplikat usaha; putuskan sebelum konfirmasi."
    ),
    # Temuan: baris dapat diimpor dengan catatan kualitas.
    "ATRIBUT_KOSONG": Finding(TEMUAN, "Atribut kosong di sumber; nilai tetap kosong."),
    "ATRIBUT_TIDAK_ADA_DI_SUMBER": Finding(
        TEMUAN, "Atribut wajib tidak tersedia di sumber (kolom tidak dipetakan)."
    ),
    "FORMAT_TIDAK_VALID": Finding(
        TEMUAN, "Format tidak valid; nilai tidak dipindahkan ke data usaha."
    ),
    "FORMAT_TIDAK_VALID_ANGKA_EXCEL": Finding(
        TEMUAN,
        "Tersimpan sebagai angka di Excel sehingga nol awal atau digit dapat hilang; "
        "nilai tidak dipindahkan ke data usaha.",
    ),
    "TEKS_TERLALU_PANJANG": Finding(
        TEMUAN, "Teks melebihi batas panjang; nilai tidak dipindahkan dan tidak dipotong."
    ),
    "MODAL_DINORMALISASI": Finding(TEMUAN, "Modal dinormalisasi dari teks sumber."),
    "MODAL_DIKOSONGKAN_STAF": Finding(TEMUAN, "Modal dikosongkan oleh staf saat impor."),
    "WILAYAH_DIKOREKSI": Finding(TEMUAN, "Desa dipilih staf dari referensi wilayah."),
    "MODAL_DIKOREKSI": Finding(TEMUAN, "Modal diisi staf sebagai koreksi."),
    "DUPLIKAT_DIIMPOR_TERPISAH": Finding(
        TEMUAN, "Kemungkinan duplikat diputuskan staf untuk diimpor sebagai usaha terpisah."
    ),
}


def finding_message(code: str) -> str:
    return FINDINGS[code].message


def make_finding(field: str, code: str) -> dict:
    return {"field": field, "code": code, "severity": FINDINGS[code].severity}


def row_status(findings: list[dict], *, excluded: bool) -> str:
    """`DIKECUALIKAN` mengesampingkan semua; ada MASALAH → `BERMASALAH`; ada TEMUAN → bertemuan."""
    if excluded:
        return "DIKECUALIKAN"
    severities = {FINDINGS[f["code"]].severity for f in findings}
    if MASALAH in severities:
        return "BERMASALAH"
    if TEMUAN in severities:
        return "VALID_DENGAN_TEMUAN"
    return "VALID"
