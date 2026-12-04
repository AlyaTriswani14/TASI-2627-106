# Prototipe Pendataan dan Standardisasi UMKM

Panduan pembangunan prototipe penelitian TASI-2627-106 untuk DKUKMPP Kabupaten Toba. Aplikasi membantu operator desa menghimpun data UMKM, memetakan jenis usaha ke KBLI 2025, dan menyerahkan keluaran yang perlu diperiksa kepada staf dinas.

**Status 3 Desember 2026:** fitur `001-fondasi-pendataan` (`T0`–`T2`, Fase 1–8) selesai dibangun dan diverifikasi secara otomatis (`pytest`, `ruff`, `typecheck`, `Vitest`, `Playwright` desktop & ponsel `390 px`, `OpenAPI`). Pengujian penerimaan manusia (`SC-002`) dan gladi manual peramban lengkap oleh pengguna dicatat terpisah di bawah.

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
- **Gunakan `127.0.0.1`, bukan `localhost`, pada `DATABASE_URL` dan `TEST_DATABASE_URL` di `.env`** (KT-43). Di Windows `localhost` dicoba lewat IPv6 (`::1`) lebih dulu, padahal port basis data hanya dibuka di `127.0.0.1`; koneksi menggantung. Gejalanya: `uvicorn` menggantung pada `/api/health` dan `pytest` sekitar 10 menit. Dengan `127.0.0.1`, `pytest` penuh selesai dalam sekitar 2 menit. `.env.example` sudah memakai `127.0.0.1`.

## Perintah fitur 001 Fase 2 / tahap T1 (sudah dijalankan, 29 November 2026)

```text
# Backend (dari folder Apps/backend; Git Bash dan PowerShell sama)
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (dari folder Apps/frontend), proksi /api ke port 8000
npm run dev
# buka http://localhost:5173/masuk
```

Akun demo dibuat oleh seed (`uv run python -m app.seed --reset`). Semuanya memakai satu kata sandi dari `SEED_DEMO_PASSWORD` di `Apps/.env`. Isi sendiri nilainya sebelum seed dijalankan; nilainya tidak ditulis di repositori atau di halaman masuk.

| Akun | Peran | Desa | Akses pada T1 |
| --- | --- | --- | --- |
| `operator.desa.a` | Operator desa | Desa Contoh A | daftar, cari, detail usaha desa A saja |
| `operator.desa.b` | Operator desa | Desa Contoh B | daftar, cari, detail usaha desa B saja |
| `staf.dinas` | Staf dinas | — | baca semua desa, filter kecamatan/desa |
| `pimpinan` | Pimpinan | — | ditolak (403) pada data usaha |

Hasil 29 November 2026: `pytest` penuh 183 lulus (1 menit 40 detik, `TEST_DATABASE_URL` dengan host `127.0.0.1`); `ruff check` lulus; `npm run typecheck`, `npm run test` (14 lulus), dan `npm run build` lulus. Bukti lewat HTTP pada data seed: operator desa B mendapat 0 hasil saat mencari nama pengusaha, nama usaha, atau NIK usaha desa A; detail record desa A menghasilkan 404 yang identik byte demi byte dengan UUID acak; staf melihat 8 usaha; pimpinan 403; tanpa sesi 401. `APP_MODE=research` gagal saat startup sebelum layanan menerima permintaan. Ini pengujian aplikasi, bukan evaluasi penelitian.

Batas T1: belum ada endpoint tulis; pembatasan desa baru dibuktikan untuk **membaca**. Halaman `/masuk` diperiksa Julius di peramban (29 November 2026): halaman tampil, daftar akun demo tanpa kata sandi muncul, masuk sebagai `operator.desa.a` berhasil dengan header yang benar, Keluar kembali ke `/masuk`, dan `/` tanpa sesi diarahkan ke `/masuk`.

## Status fitur 001 Fase 3 / sebagian T2 (sudah dijalankan, 29 November 2026)

Fase 3 menambah formulir tambah/ubah, daftar, detail, validasi tiga lapis, dan ubah status dengan alasan. Endpoint baru: `POST /api/businesses`, `PUT /api/businesses/{id}`, `POST /api/businesses/{id}/status` (header `Idempotency-Key` wajib), `GET /api/reference/form-options`. Rute frontend: `/umkm`, `/umkm/baru`, `/umkm/:id`, `/umkm/:id/ubah`. Tidak ada perintah baru; perintah Fase 1–2 di atas tetap berlaku.

Hasil 29 November 2026:

- `uv run pytest` (Git Bash, Apps/backend): 319 lulus, 3 menit 16 detik. Termasuk `test_validation.py` (daftar SC-006), `test_businesses.py`, `test_status.py`, baris tulis `test_access_village.py` (operator B 404 identik dengan UUID acak pada PUT dan ubah status, juga dengan isi tidak valid; 422 wilayah saat mengirim desa A/A2; staf, pimpinan, operator tanpa desa 403; tanpa sesi 401), dan form-options di `test_reference.py`.
- `uv run ruff check .`: lulus.
- `npm run typecheck`, `npm run test` (58 lulus, termasuk `validation.test.ts`), `npm run build` (PowerShell, Apps/frontend): lulus.
- Bukti HTTP pada uvicorn lokal dengan data seed (akun `operator.desa.a`/`operator.desa.b`): modal `"2,5 jt"` → 422 dengan pesan pada `capital_idr`; modal `2500000` → 201 revisi 1; dibuka ulang dengan NIK `0999010101909901`, NIB `0012345678901`, telepon `08001234567` utuh; ubah lama usaha → revisi 2; ubah status tanpa alasan → 422 pada `reason`, dengan alasan → BERHENTI revisi 3; operator B: GET/PUT/ubah status record itu → 404 identik dengan UUID acak, POST dengan desa A → 422 pada `village_code`; record tidak berubah. Usaha sintetis "Usaha Contoh Bukti API" yang ditambahkan bukti ini dihapus dengan `uv run python -m app.seed --reset` (30 November 2026: 3 desa, 4 akun, 8 usaha data awal sintetis).

Ini pengujian aplikasi, bukan evaluasi penelitian.

Batas Fase 3 di atas kini sudah diselesaikan pada Fase 4–8 (3 Desember 2026): jejak audit `/umkm/:id/riwayat` (`GET /api/businesses/{id}/audit-events`), idempotensi kiriman `idempotency_keys`, peringatan duplikat dalam desa (`DUPLICATE_REVIEW_REQUIRED`, `GET /api/businesses/{id}/duplicate-checks`), draf server `/draf` (`GET/POST/PUT/DELETE /api/drafts`) + banner koneksi terputus + dialog masuk ulang, filter wilayah staf dinas, halaman pemberitahuan `/rekap` pimpinan, keselarasan OpenAPI + pesan field KT-47/KT-48, uji persistensi & `503`, serta perapian kotak komponen UI.

## Status fitur 001 lengkap / titik henti T2 (3 Desember 2026)

### Perintah yang sudah diverifikasi (PowerShell & Git Bash)

Prasyarat: `uv` (`0.13.12`, mengelola Python `3.12`), Node.js `24.18`, serta basis data PostgreSQL 17 pada `127.0.0.1:5432` berisi `umkm` dan `umkm_test` (via `docker compose up -d db` dari `Apps/` **atau** PostgreSQL 17 lokal seperti Laragon PostgreSQL `17.12`). Salin `.env.example` menjadi `Apps/.env` lalu isi `POSTGRES_PASSWORD`, `SEED_DEMO_PASSWORD`, serta `DATABASE_URL`/`TEST_DATABASE_URL` memakai host `127.0.0.1`. Jangan commit `.env`.

**PowerShell:**

```powershell
# Migrasi & seed (dari G:\TASI-2627-106\Apps\backend)
uv sync
uv run alembic upgrade head
uv run python -m app.seed --reset
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (terminal kedua, dari G:\TASI-2627-106\Apps\frontend; huruf drive BESAR untuk Vitest KT-40)
npm.cmd ci
npm.cmd run dev   # buka http://localhost:5173/masuk

# Uji & lint (dari masing-masing direktori)
uv run ruff check .
uv run pytest tests/unit
uv run pytest tests/integration
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
npx.cmd playwright install chromium   # sekali
npm.cmd run test:e2e
```

**Git Bash:**

```bash
# Dari Apps/backend
uv sync && uv run alembic upgrade head && uv run python -m app.seed --reset
uv run ruff check . && uv run pytest

# Dari Apps/frontend (gunakan huruf drive besar, mis. /g/TASI-2627-106/Apps/frontend)
npm run typecheck && npm run test && npm run build && npm run test:e2e
```

### Akun demo (tanpa kata sandi di repositori)

Kata sandi keempat akun dibaca dari `SEED_DEMO_PASSWORD` di `Apps/.env` saat `uv run python -m app.seed --reset` dijalankan:

| Akun | Peran | Desa | Akses pada T2 |
| --- | --- | --- | --- |
| `operator.desa.a` | Operator desa | Desa Contoh A | daftar, tambah, ubah, ubah status, riwayat audit, draf (`/draf`), duplikat desa A saja |
| `operator.desa.b` | Operator desa | Desa Contoh B | sama seperti di atas, hanya untuk Desa Contoh B |
| `staf.dinas` | Staf dinas | — | baca semua desa + filter Kecamatan/Desa, baca detail & riwayat audit; tanpa tombol tulis |
| `pimpinan` | Pimpinan | — | hanya halaman pemberitahuan `/rekap`; akses usaha/draf/form-options ditolak `403` |

### Hasil uji terverifikasi (3 Desember 2026)

- `uv run ruff check .`: **lulus** (`All checks passed!`).
- `uv run pytest` (Laragon PostgreSQL `17.12` pada `umkm_test`): **371/371 lulus** (`tests/unit` **161/161** termasuk `test_openapi_contract.py` & validasi `KT-48`; `tests/integration` **210/210** termasuk `test_access_village.py`, `test_audit.py`, `test_idempotency.py`, `test_duplicates.py`, `test_drafts.py`, `test_staff_leader.py`, `test_persistence.py`, `test_service_unavailable.py`, `test_log_privacy.py`).
- `npm.cmd run typecheck`, `npm.cmd run test` (**62/62 lulus**, 4 berkas termasuk `viteProxyLog.test.ts` & `auditFormat.test.ts`), dan `npm.cmd run build` (118 modul): **lulus**.
- `npm.cmd run test:e2e` (Playwright `chromium-1255`): **2/2 lulus** (`desktop` 12,1 dtk; `ponsel` `390 px` 7,3 dtk; 34,1 dtk total); `seed --reset` dijalankan ulang sesudahnya.
- Pengaman mode & privasi: `APP_MODE=research` terbukti gagal saat startup (`ResearchModeError`); pemeriksaan `localStorage`/`sessionStorage`/`indexedDB` di `Apps/frontend/src` kosong; `grep` NIK 16 digit di luar `Apps/data/synthetic/` dan berkas uji hanya menemukan penanda sintetis `0999…`; log stdout/stderr backend (`test_log_privacy.py`) dan logger proksi Vite (`viteProxyLog.test.ts`) bersih dari query, token, dan identitas.

### Batas tahap, SC-002, dan dependensi yang belum tersedia

- **Batas tahap:** Seluruh data bersifat sintetis; status standardisasi masih `SIMULASI` (`"Simulasi — belum distandardisasi"`) tanpa kode KBLI atau model LLM/embedding; halaman `/rekap` hanya pemberitahuan menuju fitur 005. Semua hasil di atas adalah **pengujian perangkat lunak**, bukan evaluasi RQ1–RQ3.
- **SC-002 (uji peserta manusia):** **BELUM DIUJI** — Playwright (`34,1 dtk`) membuktikan kelengkapan alur otomatis, bukan durasi operator manusia. Pengukuran manusia terpisah (`< 300 dtk` pada desktop dan ponsel dengan 2 peserta non-RQ3) menunggu ketersediaan peserta (`quickstart.md §4.1`). Pemeriksaan manual DevTools Offline (`T089`) dan gladi manual penuh (`T098`) juga menunggu sesi uji manual oleh Julius.
- **Dependensi yang belum tersedia (untuk tahap berikutnya):** referensi wilayah resmi Kemendagri (menggantikan desa contoh `99.99…`), kamus resmi KBLI 2025 (Peraturan BPS 7/2025 untuk Tahap T4), pedoman/glosarium KBLI dari DKUKMPP, pilihan model LLM/embedding hasil benchmarking, serta peserta uji penerimaan SC-002.
