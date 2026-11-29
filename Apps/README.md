# Prototipe Pendataan dan Standardisasi UMKM

Panduan pembangunan prototipe penelitian TASI-2627-106 untuk DKUKMPP Kabupaten Toba. Aplikasi membantu operator desa menghimpun data UMKM, memetakan jenis usaha ke KBLI 2025, dan menyerahkan keluaran yang perlu diperiksa kepada staf dinas.

**Status 29 November 2026:** fitur 001 Fase 1 (kerangka proyek, basis data, seed sintetis, kerangka frontend) sudah dibangun dan diuji; autentikasi, formulir, dan daftar UMKM (Fase 2 dan seterusnya) belum dibuat.

## Dokumen kerja

1. [Aturan kerja Agent](AGENTS.md): batas pekerjaan dan aturan yang harus dipertahankan saat implementasi.
2. [Panduan implementasi](docs/PANDUAN_IMPLEMENTASI_AGENT.md): kebutuhan, rancangan aplikasi, model data, tahap pengerjaan, dan kriteria penerimaan.

Acuan kebutuhan adalah PDF yang ditunjuk pengguna, berjudul **Retrieval-Grounded Large Language Models for Standardizing Micro, Small, and Medium Enterprise Data in Local Government**, bukan ringkasan penelitian lama pada README root. Rujukan halaman dan identitas sumber tercatat dalam panduan.

## Hasil yang dituju

- Operator desa dapat menambah dan memperbarui data desanya melalui formulir responsif.
- Validasi wilayah, modal, identitas, dan peringatan duplikasi bekerja sebelum data digunakan.
- Layanan standardisasi menggunakan kandidat KBLI resmi, dengan pemeriksaan keluaran dan verifikasi manusia.
- Staf dinas dapat mengimpor, memverifikasi, merekap, dan mengekspor data.
- Rekaman proses mendukung eksperimen RQ1, evaluasi kualitas data RQ2, dan evaluasi pengguna RQ3.
- SAW menjadi fitur pendukung dengan bobot dan kuota yang dapat dijelaskan.

Stack dalam proposal: **React + FastAPI/Python + PostgreSQL/pgvector**. Model LLM dan embedding dipilih melalui benchmarking; panduan tidak menetapkan model pemenang.

## Urutan pengerjaan

| Tahap | Hasil |
| --- | --- |
| T0 | Kontrak data, keputusan teknis awal, dan data sintetis |
| T1 | Fondasi aplikasi, basis data, autentikasi, dan pembatasan akses desa |
| T2 | Formulir dan daftar UMKM yang benar-benar menyimpan data |
| T3 | Impor dengan pratinjau, pemeriksaan kualitas, dan peringatan duplikasi |
| T4 | Kamus resmi, retrieval, adapter model, dan benchmarking pengembangan |
| T5 | Standardisasi terintegrasi, antrean verifikasi, dan audit |
| T6 | Dashboard, ekspor, status pengiriman, dan SAW |
| T7 | Instrumen penelitian, pemeriksaan menyeluruh, dan paket uji coba |

T0–T2 menghasilkan demo pertama. Prototipe siap penelitian baru setelah kebutuhan T3–T7 yang relevan selesai dan dependensi penelitian tersedia.

## Memulai implementasi

Implementasi tidak dimulai dengan satu prompt langsung. Setiap fitur melewati alur Spec Kit yang dijelaskan di `CLAUDE.md` root: `/speckit-constitution` (sekali) → `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-checklist` (opsional) → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement` → `/speckit-converge`. Kode baru ditulis setelah `tasks.md` disetujui Julius.

Prompt siap pakai untuk setiap langkah, P0 (orientasi) sampai P9 (penutup sesi), ada di [docs/PROMPT_PENGERJAAN.md](docs/PROMPT_PENGERJAAN.md). Cara menyiapkan dan menjalankan Claude Code dengan Spec Kit di Windows ada di [docs/PANDUAN_PENGGUNAAN.md](docs/PANDUAN_PENGGUNAAN.md). Fitur pertama (001) mencakup T0–T2.

Panduan lengkap juga menyediakan kriteria penerimaan untuk tahap lanjutan. Perintah menjalankan aplikasi baru ditambahkan setelah implementasi dan verifikasi, sehingga README ini belum memuat perintah instalasi yang seolah-olah sudah berfungsi.

## Perintah fitur 001 Fase 1 (sudah dijalankan, 29 November 2026)

Prasyarat: Docker Desktop, uv, Node.js 24. Salin `.env.example` menjadi `.env` lalu isi `POSTGRES_PASSWORD`, `SEED_DEMO_PASSWORD`, dan kata sandi pada `DATABASE_URL`/`TEST_DATABASE_URL`. Jangan commit `.env`.

```text
# Basis data (dari folder Apps)
docker compose up -d db

# Backend (dari folder Apps/backend; diuji di Git Bash)
uv run alembic upgrade head
uv run python -m app.seed --reset
uv run pytest
uv run ruff check .

# Frontend (dari folder Apps/frontend; diuji di PowerShell)
npm run typecheck
npm run test
npm run build
```

Hasil 29 November 2026: `pytest` 133 lulus (termasuk uji T009, T010, T016 dan migrasi `0003`); `ruff check` lulus; seed menghasilkan 3 desa, 4 akun, 8 usaha sintetis; `typecheck` dan `build` lulus; Vitest 14 lulus. Ini pengujian aplikasi, bukan evaluasi penelitian.

Catatan Windows:

- **Vitest harus dijalankan dari path dengan huruf drive besar.** Jika terminal (misalnya VS Code) membuka folder sebagai `c:\...`, Vitest gagal dengan "failed to find the current suite" dan tidak menjalankan uji. Jalankan dulu `Set-Location C:\Boos\Github\TASI-2627-106\Apps\frontend` (sesuaikan lokasi repositori), lalu `npm run test` (KT-40).
- Inisialisasi pertama basis data dan `pytest` lambat di Docker Desktop dengan disk lambat (pytest sekitar 10 menit karena skema uji dibangun ulang tiap sesi). Jika kontainer berhenti saat inisialisasi pertama, jalankan lagi `docker compose up -d db`.

