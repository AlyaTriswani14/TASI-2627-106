# TASI-2627-106

Repositori Tugas Akhir — Program Studi Sarjana Sistem Informasi, Institut Teknologi Del.

## Judul

*Retrieval-Grounded Large Language Models for Standardizing Micro, Small, and Medium Enterprise Data in Local Government*

Studi kasus: Dinas Koperasi, Usaha Kecil dan Menengah, Perdagangan dan Perindustrian (DKUKMPP) Kabupaten Toba.

## Tim

| NIM | Nama |
|---|---|
| 12S23021 | Eunike Martupa Purba |
| 12S23035 | Julius Kaisar Bona Theo Sinaga |
| 12S23038 | Alya Triswani |

## Ringkasan

Data UMKM direkap dinas dari lembar kerja yang dikirim desa. Kolom jenis usaha diisi sebagai teks bebas, sehingga kegiatan yang sama ditulis berbeda dan sulit direkap. Penelitian ini mengembangkan dan mengevaluasi *prototype* pendataan UMKM yang memakai *large language model* (LLM) untuk memetakan isian jenis usaha ke KBLI 2025, dengan pilihan kode dibatasi pada kandidat hasil penelusuran kamus KBLI (*retrieval-grounded*). Penelitian memakai paradigma *design science research*.

## Pertanyaan Penelitian

1. **RQ1:** Seberapa akurat *retrieval-grounded* LLM memetakan deskripsi usaha UMKM ke KBLI 2025 dibandingkan dengan pencocokan leksikal dan LLM tanpa penelusuran referensi?
2. **RQ2:** Bagaimana perbedaan akurasi atribut dan tingkat duplikasi data UMKM antara pendataan menggunakan *prototype* dan pendataan berbasis lembar kerja?
3. **RQ3:** Bagaimana perbedaan efisiensi entri data UMKM berdasarkan waktu penyelesaian dan jumlah kesalahan entri antara penggunaan *prototype* dan pendataan berbasis lembar kerja?

## Struktur Repositori

| Folder | Isi |
|---|---|
| `Dokumen/proposal/` | Naskah LaTeX proposal Tugas Akhir |
| `Apps/` | Kode *prototype* dan *pipeline* standardisasi KBLI |
| `Apps/dataset/` | Lokasi data mentah dinas — **tidak dilacak git** (lihat bagian Data) |

## Kompilasi Dokumen

Dari folder `Dokumen/proposal/`, kompilasi `final-project-proposal.tex` dengan pdfLaTeX + BibTeX (pdfLaTeX → BibTeX → pdfLaTeX → pdfLaTeX), memakai MiKTeX, TeX Live, atau Overleaf. Berkas bantu kompilasi (`.aux`, `.log`, `.bbl`, dll.) tidak dilacak git; lihat `.gitignore` di root.

## Data dan Kerahasiaan

Berkas data dinas memuat NIK dan nomor HP pelaku usaha, sehingga **tidak boleh di-*commit***. Pola `Apps/dataset/*.xlsx` sudah tercantum di `.gitignore`. Data hanya disimpan di perangkat anggota tim, dan yang dipakai untuk analisis adalah versi pseudonim tanpa identitas pribadi.
