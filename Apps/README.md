# Prototipe Pendataan dan Standardisasi UMKM

Panduan pembangunan prototipe penelitian TASI-2627-106 untuk DKUKMPP Kabupaten Toba. Aplikasi membantu operator desa menghimpun data UMKM, memetakan jenis usaha ke KBLI 2025, dan menyerahkan keluaran yang perlu diperiksa kepada staf dinas.

**Status 15 Desember 2026:** Penjelajah & Detail KBLI 2025 dibuka sebagai halaman awal publik tanpa sesi login dengan tombol `Masuk` di header (`KT-179`, `FR-007`), dan lapisan tampilan frontend dimigrasikan ke **Tailwind CSS v4** (`tailwindcss` `4.3.5` + `@tailwindcss/vite` `4.3.5`, `KT-180`) dengan token tema sistem informasi dinas. Diverifikasi otomatis: `pytest` unit `637/637` + integrasi akses/privasi KBLI `47/47`, `typecheck`, `Vitest` `128/128`, `build`, dan `Playwright` `14/14` (`desktop` & `ponsel`).

**Status 10 Desember 2026:** fitur `003-kamus-kbli-dan-benchmark` (tahap T4, Fase 1–7, T001–T134) selesai dibangun dan diuji otomatis; gladi manual peramban (`quickstart.md §4` 1–19), pencocokan 30 entri PDF oleh manusia (`kbli_pdf_check record`), dan uji kesetaraan `pgvector` di Compose **BELUM DIUJI/DILAKUKAN**. Semua run memakai simulasi/sintetis dan **tidak menghasilkan angka penelitian atau model pemenang**. Lihat "Status fitur 003 Fase 7 / titik henti T4" di bawah.

**Status 9 Desember 2026:** fitur `002-impor-dan-kualitas-data` (tahap T3, Fase 1–9, T001–T116) selesai dibangun dan diuji otomatis; gladi manual peramban dan pengukuran SC-002 **BELUM DIUJI**. Lihat "Status fitur 002 Fase 9 / titik henti T3" di bawah. **Data asli dinas tidak boleh diimpor** sampai pemusnahan snapshot (FR-033, KT-81) dibangun dan diuji.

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

- **Vitest harus dijalankan dari path dengan huruf drive besar.** Jika terminal (misalnya VS Code) membuka folder sebagai `c:\...`, Vitest gagal dengan "failed to find the current suite" dan tidak menjalankan uji. Jalankan dulu `Set-Location G:\TASI-2627-106\Apps\frontend` (lokasi repositori saat ini, KT-84; sesuaikan bila dipindah), lalu `npm run test` (KT-40).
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
| `operator.desa.a` | Operator desa | Desa Hutanamora (12.12.01.2003, Kec. Balige) | daftar, cari, detail usaha desa A saja |
| `operator.desa.b` | Operator desa | Desa Sintong Marnipi (12.12.02.2003, Kec. Laguboti) | daftar, cari, detail usaha desa B saja |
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
| `operator.desa.a` | Operator desa | Desa Hutanamora (12.12.01.2003, Kec. Balige) | daftar, tambah, ubah, ubah status, riwayat audit, draf (`/draf`), duplikat desa A saja |
| `operator.desa.b` | Operator desa | Desa Sintong Marnipi (12.12.02.2003, Kec. Laguboti) | sama seperti di atas, hanya untuk Desa Sintong Marnipi |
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
- **Dependensi yang belum tersedia (untuk tahap berikutnya):** referensi wilayah Kemendagri (sejak 15 Des 2026 dimuat dari kompilasi sekunder, belum dicocokkan dengan lampiran resmi; KT-188), kamus resmi KBLI 2025 (Peraturan BPS 7/2025 untuk Tahap T4), pedoman/glosarium KBLI dari DKUKMPP, pilihan model LLM/embedding hasil benchmarking, serta peserta uji penerimaan SC-002.

## Status fitur 002 Fase 1–3 / MVP impor (5 Desember 2026)

Staf dinas dapat mengunggah `.xlsx` (≤ 10 MB, ≤ 5.000 baris per sheet), memilih sheet dan baris header, memetakan kolom ke 11 atribut acuan (usulan dari sinonim contoh), melihat pratinjau dengan status dan temuan per baris, mengoreksi desa/modal atau mengecualikan baris, lalu mengonfirmasi dalam satu transaksi. Rute: `POST/GET /api/imports`, `GET /api/imports/{id}`, `POST …/header`, `PUT/GET …/preview`, `GET …/rows`, `PATCH …/rows/{row_number}`, `POST …/commit` (semua khusus staf; operator dan pimpinan 403). Halaman: `/impor`, `/impor/baru`, `/impor/:id`. Usaha hasil impor tampil berlabel "Impor" pada daftar dan detail. Migrasi baru 0004–0006; dependensi `openpyxl` 3.1.5 dan `defusedxml` 0.7.1. Keputusan implementasi: KT-84–KT-98.

Perintah sama dengan bagian fitur 001 di atas (migrasi `uv run alembic upgrade head` sampai `0006_trigger_aturan`).

Hasil 5 Desember 2026 (data sintetis saja; fixture di `data/synthetic/impor_002_*`):

- `uv run ruff check .`: lulus.
- `uv run pytest tests/unit`: **334/334 lulus**; `uv run pytest tests/integration` (Laragon PostgreSQL 17.12, `umkm_test`): **276/276 lulus** (4 menit 24 detik; diulang setelah revisi KT-87), termasuk `test_import_flow.py`, `test_import_atomic.py`, `test_import_idempotency.py` (dua utas bersamaan), `test_import_access.py`, `test_business_import_provenance.py`.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck`, `npm.cmd run test` (**79/79 lulus**, 5 berkas termasuk `importFormat.test.ts`), `npm.cmd run build`: lulus; `npm.cmd run test:e2e` fitur 001: **2/2 lulus** (desktop dan 390 px).
- Uji asap Playwright sementara alur impor di peramban (desktop; unggah → pemetaan → pratinjau → kecualikan → konfirmasi ditolak `ROWS_UNRESOLVED`): lulus tanpa galat runtime; berkasnya dihapus. E2E impor resmi adalah T107 (Fase 9).

Batas fase ini: deteksi impor ulang, pembatalan, dan unduh berkas sumber (US2, Fase 4); deteksi duplikat (US3; baris duplikat fixture belum ditandai); skala usaha (US5) belum dibangun. Sinonim header berlabel contoh dan belum diuji pada struktur workbook dinas. Ini pengujian aplikasi, bukan evaluasi penelitian.

## Status fitur 002 Fase 4 / US2 snapshot, impor ulang, pembatalan (8 Desember 2026)

Ditambahkan: deteksi impor ulang berkas + sheet yang pernah dikonfirmasi (saat unggah, `POST …/header`, `PUT …/preview` dengan `reimport_ack` beralasan, dan diulang saat konfirmasi di bawah kunci penasihat), `DELETE /api/imports/{id}` (pembatalan; berkas dan baris dihapus), `GET /api/imports/{id}/source-file` (berkas asli, header `X-SHA256`), dan `GET /api/businesses/{id}/import-source` (khusus staf). UI: peringatan impor ulang dengan alasan wajib, tombol "Batalkan impor" (dua langkah), "Unduh berkas sumber", riwayat batch, dan panel "Nilai sumber impor" pada detail usaha (staf). Tanpa migrasi baru. Keputusan: KT-99–KT-104; KT-87 direvisi dan kontrak 002 diselaraskan.

Hasil 8 Desember 2026 (data sintetis saja):

- `uv run ruff check .`: lulus. `uv run pytest tests/unit`: **335/335 lulus**. `uv run pytest tests/integration`: **293/293 lulus** (4 menit 8 detik), termasuk `test_import_snapshot.py`, `test_reimport.py` (dua konfirmasi bersamaan: satu 200, satu 409), `test_import_cancel.py`.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` lulus; `npm.cmd run test` **88/88 lulus** (6 berkas, termasuk `importSourceFormat.test.ts`); `npm.cmd run test:e2e` **2/2 lulus**.
- Uji asap Playwright sementara (desktop; berkas sintetis satu baris): impor ulang → peringatan → alasan wajib → pratinjau → riwayat batch → unduh (bytes identik) → batalkan → panel nilai sumber: lulus tanpa galat runtime; berkasnya dihapus.

Batas: deteksi duplikat (US3) dan skala usaha (US5) belum dibangun. Pemusnahan snapshot (FR-033) masih ditunda, jadi **data asli dinas tetap tidak boleh diimpor**. Ini pengujian aplikasi, bukan evaluasi penelitian.

## Status fitur 002 Fase 5 / US3 peringatan duplikat impor dan antrean pasangan (9 Desember 2026)

Ditambahkan: kandidat duplikat pada pratinjau impor (R10: desa sama dan NIK sama, atau nama pemilik + jenis usaha ternormalisasi sama; di dalam berkas dan terhadap usaha yang ada), kode `DUPLIKAT_BELUM_DIPUTUSKAN` (bermasalah) dan `DUPLIKAT_DIIMPOR_TERPISAH` (temuan), aksi baris `DUPLIKAT_IMPOR_TERPISAH` (alasan wajib) dan `DUPLIKAT_KECUALIKAN`, pemeriksaan ulang saat konfirmasi (409 `DUPLICATE_REVIEW_REQUIRED` + `row_numbers`), pencatatan `duplicate_reviews` bersumber `IMPOR` beserta audit `DUPLICATE_CONTINUED`, dan antrean staf `/api/duplicate-pairs` (daftar, detail, penandaan dengan `expected_version` dan `Idempotency-Key`). UI: bagian "Kemungkinan duplikat" pada dialog koreksi baris, halaman `/duplikat` dan `/duplikat/:id` (khusus staf) tanpa tombol gabung atau hapus. Tanpa migrasi baru; seed dan fixture tidak diubah. Keputusan: KT-105–KT-111.

Hasil 9 Desember 2026 (data sintetis saja):

- `uv run ruff check .`: lulus. `uv run pytest tests/unit`: **342/342 lulus**. `uv run pytest tests/integration`: **305/305 lulus** (4 menit 36 detik), termasuk `test_import_duplicates.py`, `test_duplicate_pairs.py`, `test_duplicates.py` (fitur 001, tidak diubah), `test_fixture_synthetic.py`, dan `test_seed.py`.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` lulus; `npm.cmd run test` **93/93 lulus** (termasuk `duplicateFormat.test.ts`); `npm.cmd run test:e2e` **2/2 lulus**.

Batas: penggabungan usaha tidak dibangun (sesuai aturan, tidak ada penggabungan otomatis). Skala usaha (US5) dan normalisasi modal lanjutan (Fase 6) belum dikerjakan. Pemusnahan snapshot (FR-033) masih ditunda, jadi **data asli dinas tetap tidak boleh diimpor**. Ini pengujian aplikasi, bukan evaluasi penelitian.

## Status fitur 002 Fase 6 / US4 asal nilai modal (9 Desember 2026)

Setiap usaha hasil impor menyimpan modal terkini, teks sumber (≤ 100 karakter; hanya ditampilkan ke staf), asal nilai (`IMPOR_ANGKA_SUMBER`, `IMPOR_NORMALISASI`, `IMPOR_KOREKSI_STAF`, `IMPOR_DIKOSONGKAN_STAF`, `IMPOR_KOSONG_SUMBER`), dan versi aturan `modal-v1`. Perubahan modal lewat formulir mengubah asal menjadi `ISIAN` tanpa menghapus teks sumber; formulir tetap hanya menerima bilangan bulat rupiah. Sebagian besar sudah dibangun di Fase 3; Fase 6 menambah uji `test_capital_provenance.py` dan menampilkan hasil normalisasi di samping nilai sumber pada pratinjau impor. Tanpa migrasi baru. Keputusan: KT-112–KT-113.

Hasil 9 Desember 2026 (data sintetis saja):

- `uv run ruff check .`: lulus. `uv run pytest tests/unit`: **342/342 lulus**. `uv run pytest tests/integration`: **310/310 lulus** (5 menit 27 detik). Target T084 (`test_capital_normalization.py`, `test_rule_loading.py`, `test_capital_provenance.py`): **71/71 lulus**.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` lulus; `npm.cmd run test` **95/95 lulus**; `npm.cmd run test:e2e` **2/2 lulus**.

Batas: skala usaha (US5, Fase 7) belum dibangun. Pemusnahan snapshot (FR-033) masih ditunda, jadi **data asli dinas tetap tidak boleh diimpor**. Ini pengujian aplikasi, bukan evaluasi penelitian.

## Status fitur 002 Fase 7 / US5 skala usaha PP 7/2021 (9 Desember 2026)

Setiap usaha (formulir, impor, seed) menyimpan **skala menurut modal** (Pasal 35 ayat 3) dan **skala menurut penjualan tahunan** (ayat 5) secara terpisah, masing-masing dengan alasan bila "belum dapat ditentukan", versi aturan (`pp7-2021-v1`), versi logika (`skala-logika-v1`), dan waktu hitung. **Tidak ada skala tunggal**: kebijakan kriteria tunggal tetap `BELUM_AKTIF` sampai ada keputusan DKUKMPP. Skala menurut penjualan memakai pemetaan kisaran **contoh** (S1–S3 → Usaha Mikro; S4 melintasi batas), berlabel "contoh, menunggu konfirmasi dinas". Tampilan menyertakan catatan bahwa PP mengecualikan tanah dan bangunan dari modal, sedangkan modal tercatat belum dipastikan mengikuti ketentuan itu. Usaha impor belum memiliki kisaran penjualan sehingga skala penjualannya "belum dapat ditentukan".

Ditambahkan: `app/services/quality/scale.py`, perintah hitung ulang, rute `GET /api/reference/scale-rule` dan `GET /api/scale-preview` (operator dan staf; pimpinan 403), atribut `scale` pada daftar/detail/simpan usaha; UI bagian "Skala usaha (PP 7/2021)" di detail, kolom "Skala modal / penjualan" di daftar, dan pratinjau skala (jeda 300 ms) di formulir. Tanpa migrasi baru. Keputusan: KT-114–KT-119.

Perintah baru (sudah dijalankan, dari `Apps/backend`), wajib setelah migrasi atau setelah versi aturan skala diganti:

```powershell
uv run python -m app.services.quality.recompute_scale
```

Hasil 9 Desember 2026 (data sintetis saja):

- `uv run python -m app.services.quality.recompute_scale` pada `umkm`: jalan pertama **10 usaha diperbarui**, jalan kedua **0**; setelah `seed --reset` (oleh Playwright) **0** karena seed sudah menghitung skala.
- `uv run ruff check .`: lulus. `uv run pytest tests/unit`: **377/377 lulus**. `uv run pytest tests/integration`: **319/319 lulus** (5 menit 47 detik). Target T095 (`test_scale_rules.py`, `test_scale_persistence.py`): **44/44 lulus**.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` lulus; `npm.cmd run test` **100/100 lulus** (termasuk `scaleFormat.test.ts`); `npm.cmd run test:e2e -- e2e/demo-t0-t2.spec.ts` **2/2 lulus** (desktop dan 390 px, selektor tidak diubah).
- Gladi manual peramban untuk tampilan skala: **BELUM DIUJI**.

Batas: matriks akses lengkap fitur 002 dikerjakan di Fase 8 (bagian berikut). Riwayat hasil skala append-only dan pembekuan skala untuk rekap/SAW ditunda ke T6. Pemusnahan snapshot (FR-033) masih ditunda, jadi **data asli dinas tetap tidak boleh diimpor**. Ini pengujian aplikasi, bukan evaluasi penelitian.

## Status fitur 002 Fase 8 / US6 akses impor khusus staf dinas (9 Desember 2026)

Matriks akses contracts 002 §4 kini teruji penuh: operator desa, operator tanpa desa, dan pimpinan ditolak (403, isi identik untuk batch/pasangan yang ada maupun UUID tebakan, satu baris log tanpa data pribadi) pada semua `/api/imports/**`, `/api/duplicate-pairs/**`, dan `GET /api/businesses/{id}/import-source`. Operator A hanya melihat usaha impor desa A, detailnya tanpa rincian batch atau teks modal sumber; operator B mendapat 404 identik dengan UUID acak (juga untuk riwayat dan pemeriksaan duplikat). Rute skala: operator dan staf 200, pimpinan dan operator tanpa desa 403.

Kode backend **tidak diubah**: pemeriksaan peran sudah ada sejak Fase 3–7, sehingga uji baru lulus sejak ditulis; daya tangkapnya diperiksa dengan uji mutasi sementara (4 uji gagal, kode dipulihkan; KT-120). Frontend: `features/businesses/importVisibility.ts` menjadi satu sumber aturan tampilan; menu "Impor data"/"Duplikat" hanya untuk staf; `/impor*` dan `/duplikat*` untuk operator dan pimpinan menampilkan "Akses ditolak" (`StateView`), tidak lagi dialihkan; detail usaha tidak meminta `import-source` untuk selain staf (KT-121).

Hasil 9 Desember 2026 (data sintetis saja):

- Dari `Apps/backend`: `uv run ruff check .` lulus. `uv run pytest tests/integration/test_import_access.py tests/integration/test_access_village.py tests/integration/test_staff_leader.py`: **69/69 lulus** (`test_import_access.py` 31 uji, termasuk 14 uji baru T098/T099).
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` lulus; `npm.cmd run test` **105/105 lulus** (termasuk `importVisibility.test.ts`); `npm.cmd run test:e2e` **2/2 lulus** (desktop dan 390 px).
- Suite penuh `pytest tests/unit` dan `tests/integration` tidak dijalankan ulang pada fase ini (kode backend tidak berubah).
- Skenario manual quickstart 002 §4 no. 17, 19, 20 dicakup uji otomatis, tetapi uji manual peramban: **BELUM DIUJI**.

Batas: Fase 9 (privasi log impor, kinerja SC-003, keselarasan OpenAPI, Playwright `impor-t3`) belum dikerjakan. Pemusnahan snapshot (FR-033) masih ditunda, jadi **data asli dinas tetap tidak boleh diimpor**. Ini pengujian aplikasi, bukan evaluasi penelitian.

## Status fitur 002 Fase 9 / titik henti T3 (9 Desember 2026)

Fase penutup menambah uji lintas fitur dan merapikan dokumen; **kode aplikasi tidak diubah**. Baru: `tests/integration/test_import_log_privacy.py` (privasi log dan audit impor pada proses uvicorn nyata), `tests/integration/test_import_performance.py` (SC-003), pemeriksaan OpenAPI yang selaras penuh dengan `specs/002-impor-dan-kualitas-data/contracts/api.md` (`tests/unit/test_openapi_contract.py`), dan Playwright `frontend/e2e/impor-t3.spec.ts`. Pembangun fixture kini menghasilkan berkas yang identik per bita (KT-122). Keputusan: KT-122–KT-124; status KT-60–KT-83 diperbarui.

### Ringkasan tahap T3 (fitur 002)

- Halaman staf: `/impor` (daftar), `/impor/baru` (unggah `.xlsx` ≤ 10 MB, ≤ 5.000 baris per sheet), `/impor/:id` (sheet, header, pemetaan, pratinjau, koreksi desa massal/modal, keputusan duplikat, konfirmasi atomik, impor ulang beralasan, pembatalan, unduh berkas sumber, riwayat batch), `/duplikat` dan `/duplikat/:id` (antrean dan penandaan pasangan, tanpa penggabungan). Operator desa dan pimpinan melihat "Akses ditolak" di halaman itu.
- Detail usaha: asal impor, temuan, "data impor belum lengkap", asal modal, skala **menurut modal** dan **menurut penjualan tahunan** secara terpisah, serta panel "Nilai sumber impor" (khusus staf).
- Fixture sintetis yang sah di `Apps/data/synthetic/`: `impor_002_campuran.xlsx` + `impor_002_campuran.kunci.json` (skenario campuran) dan `impor_002_seratus.xlsx` (SC-002), semuanya dari `backend/tests/fixtures/xlsx_builder.py`. Berkas 5.000 baris dan berkas tolak hanya dibuat di memori saat uji.

### Perintah yang sudah dijalankan (PowerShell, 9 Desember 2026)

```powershell
# Dari G:\TASI-2627-106\Apps\backend (quickstart 002 §2, T109)
uv sync
uv run alembic upgrade head                                # sampai 0006_trigger_aturan
uv run python -m app.seed --reset                          # 3 desa, 4 akun, 8 usaha sintetis
uv run python -m app.services.quality.recompute_scale      # 0 usaha diperbarui setelah seed
uv run python -m tests.fixtures.xlsx_builder --out ..\data\synthetic   # identik per bita (KT-122)

# Uji (T108)
uv run ruff check .
uv run pytest tests/unit
uv run pytest tests/integration

# Dari G:\TASI-2627-106\Apps\frontend
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
npm.cmd run test:e2e                                       # demo-t0-t2 + impor-t3, desktop dan 390 px
```

### Hasil uji aplikasi (9 Desember 2026, data sintetis saja)

- `uv run ruff check .`: lulus.
- `uv run pytest tests/unit`: **383/383 lulus** (termasuk `test_openapi_contract.py`, 8 uji).
- `uv run pytest tests/integration` (Laragon PostgreSQL 17.12, `umkm_test`): **340/340 lulus** (6 menit 20 detik), termasuk `test_import_log_privacy.py` dan `test_import_performance.py`.
- SC-003: unggah 5.000 baris 2,1 detik, `PUT preview` **3,4 detik** (ambang 60 detik) di laptop pengembang; ini uji lingkungan demo lokal, bukan klaim KNF-07.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` lulus; `npm.cmd run test` **105/105 lulus** (9 berkas); `npm.cmd run test:e2e` **4/4 lulus** (`demo-t0-t2` dan `impor-t3`, masing-masing desktop dan 390 px).
- Diulang setelah perbaikan pembangun fixture (KT-122): `ruff` lulus, unit **383/383**, integrasi **340/340** (5 menit 27 detik), `test:e2e` **4/4**.
- Perintah quickstart 002 §2 (T109): semua berhasil; perintah pembangun fixture semula menghasilkan berkas berbeda per bita pada setiap jalan (metadata waktu openpyxl), diperbaiki di KT-122.

Semua hasil di atas adalah **pengujian perangkat lunak**, bukan evaluasi penelitian RQ1–RQ3; fitur ini tidak menghasilkan hasil evaluasi kualitas data RQ2.

### Belum diuji dan batas tahap T3

- **Gladi manual peramban** skenario 1–20 quickstart 002 §4 (T110): **BELUM DIUJI**. Playwright `impor-t3` mencakup sebagian alurnya secara otomatis, tetapi tidak menggantikan gladi manual.
- **SC-002** (staf mengimpor `impor_002_seratus.xlsx` sampai konfirmasi < 10 menit): **BELUM DIUJI**.
- **Data asli dinas tidak boleh diimpor** sebelum prosedur pemusnahan snapshot FR-033 dibangun dan diuji (constitution v2.2.0 Prinsip V, KT-81). Snapshot berkas dan nilai sumber tidak dapat diubah atau dihapus setelah konfirmasi.
- **Skala menurut penjualan memakai pemetaan kisaran contoh** (berlabel "contoh, menunggu konfirmasi dinas") dan **skala tunggal belum aktif** (`BELUM_AKTIF`) sampai DKUKMPP memutuskan kebijakannya.
- Sinonim header berlabel contoh; kecocokannya dengan struktur workbook dinas belum diketahui. Referensi wilayah kini Kemendagri Kabupaten Toba (KT-188); nama desa di workbook yang memakai awalan "Desa"/"Kec." belum dicocokkan otomatis.

## Status fitur 003 Fase 3 / US1 kamus KBLI 2025 berversi (9 Desember 2026)

Kamus resmi `Apps/data/reference/Kamus_KBLI_2025.xlsx` dimuat lewat perintah internal (tidak ada endpoint unggah). Validasi menyeluruh sebelum menulis, atomik, idempoten per SHA-256; kode KBLI wajib sel teks (nol awal tidak diperbaiki), halaman `int` nonnegatif atau teks digit disimpan teks (KT-147, KT-154). Baru: `app/services/standardization/{kbli_ingest,kbli_pdf_check,research_guard}.py`, `app/api/reference_kbli.py` (`GET /api/reference/kbli/version`, semua peran yang masuk; 401 tanpa sesi; 503 `KBLI_NOT_LOADED`), `app/schemas/kbli.py`; `seed` memuat kamus yang sama. Keputusan: KT-153–KT-157.

### Perintah yang sudah dijalankan (PowerShell, `Apps/backend/`, 9 Desember 2026)

```powershell
uv run alembic upgrade head
uv run python -m app.services.standardization.kbli_ingest --file ..\data\reference\Kamus_KBLI_2025.xlsx
#   -> Kamus KBLI dimuat: versi …, jumlah per tingkat 22/87/257/519/1559, status PDF BELUM_DICOCOKKAN
uv run python -m app.services.standardization.kbli_ingest --file ..\data\reference\Kamus_KBLI_2025.xlsx
#   -> Kamus sudah dimuat (versi …); tidak ada perubahan.
uv run ruff check .; uv run pytest tests/unit; uv run pytest tests/integration
```

Opsi `--actor <username staf>` mencatat pemuat; operator/pimpinan ditolak (teruji otomatis). `uv run python -m app.seed --reset` kini juga memuat kamus (teruji lewat `test_seed.py` pada `umkm_test`; tidak dijalankan ulang pada `umkm` di sesi ini).

### Hasil uji aplikasi (data sintetis + kamus resmi)

- `uv run ruff check .`: hanya I001 lama di `tests/unit/test_row_evaluation.py` (berkas tidak disentuh).
- `uv run pytest tests/unit`: **479/479 lulus**.
- `uv run pytest tests/integration` (Laragon PostgreSQL 17.12, `umkm_test`): **443/443 lulus** (7 menit 46 detik).

### Belum dilakukan dan batas Fase 3

- **Pencocokan 30 entri terhadap PDF oleh manusia: BELUM DILAKUKAN.** Perintah `kbli_pdf_check sample`/`record` (quickstart 003 §6) belum dijalankan pada `umkm`; lembar hanya boleh di `Apps/data/reference-local/` dan diisi pemeriksa manusia, bukan agen/LLM. Status kamus tetap `BELUM_DICOCOKKAN`, sehingga mode research menolak kamus ini.
- Penjelajah KBLI dibangun di Fase 4 (lihat bagian berikut); retrieval (Fase 5) dan benchmark (Fase 6) belum dibangun. Ini pengujian perangkat lunak, bukan evaluasi penelitian.

## Status fitur 003 Fase 4 / US2 penjelajah & detail KBLI 2025 (9–10 Desember 2026) — Titik Henti Demo KBLI

Penjelajah ala OSS untuk operator desa, staf dinas, dan pimpinan (tanpa data usaha). Backend: `app/services/standardization/kbli_search.py` (peringkat kode persis → awalan kode → judul → uraian, lalu tingkat dan kode; `ILIKE` ter-escape `COLLATE "C"`; kata kunci `q` tidak dicatat di log), rute `GET /api/reference/kbli/categories`, `GET /api/reference/kbli` (`q`, `level`, `page`, `page_size` ≤ 50), `GET /api/reference/kbli/{code}` (404 `KBLI_NOT_FOUND` tanpa saran); semua memakai `current_user` (401 tanpa sesi, 503 `KBLI_NOT_LOADED`). Frontend: `/referensi/kbli` (22 kartu kategori A–V, pencarian, filter tingkat; hanya kata kunci berbentuk kode yang ditulis ke URL `?kode=`) dan `/referensi/kbli/:kode` (uraian, halaman buku/PDF BPS, versi kamus, panel Struktur Klasifikasi "Anda di sini" + turunan, catatan bahwa perizinan/risiko/PB UMKU/konversi 2020 bukan bagian prototipe); menu "KBLI 2025" untuk ketiga peran (`app/navItems.ts`). Tanpa migrasi dan tanpa dependensi baru. Keputusan: KT-158–KT-161.

### Perintah yang sudah dijalankan

```powershell
# Apps/backend/
uv run ruff check .; uv run pytest tests/unit; uv run pytest tests/integration
# Apps/frontend/ (Set-Location G:\TASI-2627-106\Apps\frontend)
npm.cmd run typecheck; npm.cmd run test; npm.cmd run build; npm.cmd run test:e2e
```

`test:e2e` memakai ulang server yang sudah berjalan di port 8000/5173 (`reuseExistingServer`). Hentikan `uvicorn` lama (tanpa `--reload`) sebelum menjalankan E2E setelah kode backend berubah; bila tidak, uji berjalan terhadap kode lama (KT-161).

### Hasil uji aplikasi (data sintetis + kamus resmi)

- `uv run ruff check .`: hanya I001 lama di `tests/unit/test_row_evaluation.py`.
- `uv run pytest tests/unit`: **479/479 lulus**; `uv run pytest tests/integration`: **501/501 lulus** (9 menit 48 detik), termasuk SC-005 (2.444 kode, kode persis urutan pertama) dan SC-004 lokal (200 permintaan campuran, p95 22 ms — satu pengukuran di laptop pengembang, bukan klaim KNF-07).
- `npm.cmd run typecheck` dan `npm.cmd run build`: lulus; `npm.cmd run test` (Vitest): **116/116 lulus**.
- `npm.cmd run test:e2e` (10 Desember 2026, server dinyalakan Playwright): **10/10 lulus** — `demo-t0-t2`, `impor-t3`, dan `kbli-t4` (3 uji) pada desktop dan 390 px. Percobaan 9 Desember terhadap server lama gagal 8 uji (KT-161).

### Belum dilakukan dan batas Fase 4

- **Pencocokan 30 entri terhadap PDF oleh manusia: BELUM DILAKUKAN**; kamus tetap `BELUM_DICOCOKKAN` (ditampilkan di penjelajah dan detail).
- **Gladi manual quickstart 003 §4 (skenario 1–8 dan 19) di peramban: BELUM DIUJI.**
- Tautan "Benchmark" untuk staf ditambahkan di Fase 6 (KT-160). Retrieval dibangun di Fase 5 (bagian berikut); benchmark (Fase 6) belum dibangun. Ini pengujian perangkat lunak, bukan evaluasi penelitian.

## Status fitur 003 Fase 5 / US3 penyamaran, BM25, embedding simulasi, fusi (10 Desember 2026)

Modul baru di `app/services/standardization/`: `text_normalizer.py` (`teks-v1`; peta singkatan kosong `Apps/experiments/configs/peta-singkatan-teks-v1.json`), `masking.py` (`penyamaran-v1`: surel, NIK/NIB/telepon termasuk pola `0812xxx`, sapaan + nama berhuruf kapital, token nama pemilik ≥ 3 huruf, frasa utuh nama usaha → `[DISAMARKAN]`; payload tiga isian; pembungkus `<data_usaha>…</data_usaha>`; `mask_raw_output` untuk Fase 6), `bm25.py` (BM25 Okapi mandiri `k1=1.2`, `b=0.75`), `embedding.py` (`simulasi-hash-v1` 256-d berlabel simulasi; adapter nyata "tidak dikonfigurasi"), `vector_store.cosine_search` (jalur `pgvector` eksak dan `python`), `build_indexes.py` (idempoten per checksum), `retrieval.py` (RRF `c=60`/linear, k ∈ {5, 10, 20}, `BM25_SAJA`, `KANDIDAT_KOSONG`, `INDEKS_TIDAK_SEPASANG`), dan `research_guard.check_retrieval`. `seed` kini juga membangun kedua indeks. Retrieval baru dipanggil dari uji; pemanggilan lewat run ada di Fase 6. Tanpa migrasi dan dependensi baru. Keputusan: KT-162–KT-167.

### Perintah yang sudah dijalankan (PowerShell, `Apps/backend/`, 10 Desember 2026)

```powershell
uv run python -m app.services.standardization.build_indexes
#   -> Indeks BM25 dibuat … (1559 kelompok, teks-v1). Indeks embedding simulasi-hash-v1 dibuat … (simulasi — bukan hasil penelitian).
uv run python -m app.services.standardization.build_indexes
#   -> … sudah ada, dipakai ulang (ID sama)
uv run python -m app.seed --reset
#   -> 3 desa, 4 akun, 8 usaha; kamus sudah dimuat; kedua indeks sudah ada, dipakai ulang
uv run ruff check .; uv run pytest tests/unit; uv run pytest tests/integration
```

### Hasil uji aplikasi (data sintetis + kamus resmi)

- `uv run ruff check .`: hanya I001 lama di `tests/unit/test_row_evaluation.py` (berkas tidak disentuh).
- `uv run pytest tests/unit`: **573/573 lulus**; `uv run pytest tests/integration`: **523 lulus, 20 skip** (12 menit 6 detik). Yang skip adalah `test_vector_parity.py` (20 kueri): "ekstensi vector tidak tersedia (Laragon)".
- Waktu retrieval satu record (`umkm`, Laragon, backend `python`, `HIBRIDA`, k=10): panggilan pertama 531 ms (mengisi cache), 40 berikutnya median 29 ms, p95 31 ms. Target uji 300 ms terpenuhi setelah cache terisi, tidak pada panggilan pertama. Ini satu pengukuran lokal, bukan klaim.

### Belum dilakukan dan batas Fase 5

- **Jalur `pgvector` dan uji kesetaraan peringkat: BELUM DIUJI** (perlu Compose `pgvector/pgvector:0.8.1-pg17`).
- ⏳ Model embedding multibahasa belum dipilih; semua indeks embedding adalah simulasi dan ditolak mode research untuk P1/P2a/P2b `HIBRIDA`. Peta singkatan `teks-v1` masih kosong.
- Kamus tetap `BELUM_DICOCOKKAN`. Benchmark, adapter model, validator, dan halaman `/benchmark` dibangun di Fase 6.

## Status fitur 003 Fase 6 / US4–US6 manifest, adapter, runner, worker, dan halaman `/benchmark` (10 Desember 2026)

Modul baru backend (`app/services/standardization/`): `manifests.py` (hanya `BENCHMARK_MANIFEST_DIRS`, tolak kunci identitas, split uji, ID ganda, ID uji aktif, berkas > 5 MB, path traversal `..`/`/`/`\`, simpan metadata saja), `adapters.py` (protokol `ModelAdapter`, simulasi 9 skenario + pencampuran modulo, lokal/proprietary hanya status `TIDAK_DIKONFIGURASI`/`BELUM_DIIMPLEMENTASI` tanpa klien HTTP dan tanpa pengalihan otomatis), `prompts.py` (baca `Apps/experiments/prompts/`, SHA-256 + isi masuk manifest run), `validator.py` (`validator-v1`, 9 kode pelanggaran termasuk `KODE_DI_LUAR_KANDIDAT` khusus P1/P2a/P2b dan batas 2 kalimat dengan pengecualian singkatan), `metrics.py` (himpunan evaluasi bersama, `LABEL_BELUM_TERSEDIA`/`BELUM_TERSEDIA`, *nearest-rank* p95, aturan seleksi tanpa kata "pemenang"), `research_guard.py` (16 kode penolakan kontrak §3.4; kasus B0-only/B1-only tetap sah dari `EMBEDDING_SIMULASI_RESEARCH`/`VECTOR_BACKEND_RESEARCH`), `runner.py` (FR-041 `businesses` utuh, pemeriksaan privasi keluaran mentah sebelum simpan, log `model_calls` + alasan token/biaya kosong), dan `worker.py` (1 thread antrean `FOR UPDATE SKIP LOCKED`, komit per record, pemulihan run yatim saat startup; `BENCHMARK_WORKER_ENABLED=false` pada uji normal). Rute khusus staf (`require_staff`, 403 untuk operator/pimpinan): 11 endpoint `/api/benchmark/**` di `app/api/benchmark.py` + `app/schemas/benchmark.py`. Frontend (`src/features/benchmark/`): `ManifestPanel`, `RunConfigForm`, `BenchmarkPage` (polling 3 dtk), `BenchmarkRunPage` (read-only berlabel simulasi, tanpa kata pemenang), rute `RequireStaff` `/benchmark` & `/benchmark/:id`, tautan `Benchmark` khusus staf di `navItems.ts`, dan gaya responsif `390 px` di `app.css`. Tanpa migrasi dan tanpa dependensi runtime baru. Keputusan: KT-168–KT-173; KT-136–KT-141, KT-144 diterapkan.

### Hasil uji aplikasi (data sintetis + kamus resmi)

- `uv run ruff check .`: hanya I001 pra-ada `tests/unit/test_row_evaluation.py` (berkas tidak disentuh).
- `uv run pytest tests/unit`: **633/633 lulus** (termasuk `test_manifests`, `test_adapters`, `test_prompts`, `test_validator`, `test_metrics`, `test_research_guard`, `test_openapi_contract`).
- `uv run pytest tests/integration` (Laragon PostgreSQL 17.12, `umkm_test`): **559 lulus, 20 skip** (22 mnt 38 dtk; `test_vector_parity.py` skip karena ekstensi `vector` tidak tersedia di Laragon). Termasuk `test_manifest_registration`, `test_benchmark_run`, `test_benchmark_calls`, `test_benchmark_worker` (thread nyata), `test_benchmark_research_mode`, `test_benchmark_access` (401/403/404), dan `test_dinas_rules_p2a`.
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` (150 modul) lulus; `npm.cmd run test` (Vitest): **126/126 lulus** (13 berkas, termasuk `benchmarkFormat.test.ts`, `runConfig.test.ts`, dan `navItems.test.ts`).
- Pemeriksaan singkat pekerja latar nyata (T121): `uvicorn` lokal di port `8010` (`BENCHMARK_WORKER_ENABLED=true`) memproses satu run B0 k=5 atas `manifest_pengembangan_kecil.json` dengan transisi `ANTRE -> BERJALAN -> SELESAI` (10/10, berlabel `simulasi/sintetis — bukan hasil penelitian`); basis data `umkm` lalu dikembalikan ke kondisi awal dengan `uv run python -m app.seed --reset`.

### Belum dilakukan dan batas Fase 6

- Semua run memakai **adapter simulasi** dan **manifest sintetis**; **tidak menghasilkan angka penelitian atau model pemenang**.
- ⏳ Model LLM lokal/proprietary, kredensial, GPU/API, tarif bertanggal, pedoman KBLI DKUKMPP (glosarium P2a/aturan pengodean/padanan klaster), gold standard 100 pengembangan + daftar 400 ID uji resmi, pencocokan PDF oleh manusia, dan pengujian jalur `pgvector` di Compose masih menunggu.
- Fase 7 (privasi log server nyata, penyelarasan penuh OpenAPI, Playwright `benchmark-t4.spec.ts`, dan gladi manual quickstart §4) belum dikerjakan.

## Status fitur 003 Fase 7 / titik henti T4 (10 Desember 2026)

Fase penutup melengkapi uji lintas fitur dan menyelaraskan kontrak API; satu penyesuaian kode aplikasi dilakukan untuk OpenAPI `GET /api/benchmark/runs/{run_id}/export` (`response_model=BenchmarkExportOut` pada `app/api/benchmark.py`, KT-174). Baru: `tests/integration/test_benchmark_log_privacy.py` (privasi log pada proses `uvicorn` terpisah, DB, dan ekspor, KT-175), 4 uji kontrak penuh fitur 003 di `tests/unit/test_openapi_contract.py` (KT-174), dan Playwright `frontend/e2e/benchmark-t4.spec.ts` (desktop & `390 px`, reset seed per proyek, KT-176). Status KT-126–KT-145 diperbarui; keputusan baru: KT-174–KT-176.

### Ringkasan tahap T4 (fitur 003)

- Halaman untuk semua peran masuk: `/referensi/kbli` (penjelajah 22 kategori A–V, pencarian, filter tingkat; `q` tidak ditulis ke URL/log) dan `/referensi/kbli/:kode` (uraian, halaman buku/PDF BPS, Struktur Klasifikasi "Anda di sini" + turunan).
- Halaman khusus staf dinas: `/benchmark` (status lingkungan, pendaftaran manifest dari folder lokal server tanpa unggah berkas, formulir konfigurasi run dari `options`, daftar run dengan polling 3 detik) dan `/benchmark/:id` (read-only: ringkasan metrik berhimpunan evaluasi bersama tanpa pemenang, hasil per record tersamar `[DISAMARKAN]`, log pemanggilan model, unduhan manifest run dan ekspor JSON). Operator desa dan pimpinan melihat "Akses ditolak" pada kedua rute dan tidak memiliki tautan Benchmark di navigasi.
- Fixture manifest sintetis di `Apps/data/synthetic/` (keluaran `tests/fixtures/manifest_builder.py`, identik per bita): `manifest_pengembangan_sintetis.json`, `manifest_pengembangan_tanpa_label.json`, `manifest_pengembangan_kecil.json`, `manifest_berisi_id_uji.json`, `manifest_split_uji.json`, `manifest_id_ganda.json`, `daftar_id_uji_sintetis.json`, dan `glosarium_uji_perangkat_lunak.json` (mode `development` saja). Berkas di `Apps/data/benchmark-local/` tidak pernah disentuh atau dibuka agen dan diabaikan Git.

### Perintah yang sudah dijalankan (PowerShell, 10 Desember 2026)

```powershell
# Dari G:\TASI-2627-106\Apps\backend (quickstart 003 §2 & §6 sample, T127)
uv run alembic upgrade head                                                                               # sampai 0008_trigger_fitur_003
uv run python -m app.seed --reset                                                                         # 3 desa, 4 akun, 8 usaha + kamus KBLI + indeks
uv run python -m app.services.standardization.kbli_ingest --file ..\data\reference\Kamus_KBLI_2025.xlsx   # diulang -> "sudah dimuat"
uv run python -m app.services.standardization.build_indexes                                               # idempoten, dipakai ulang
uv run python -m tests.fixtures.manifest_builder --out ..\data\synthetic                                  # 8 berkas, identik per bita
uv run python -m app.services.standardization.kbli_pdf_check sample --seed 20261209 --out ..\data\reference-local\lembar_periksa_kbli.json   # 30 entri (sample saja)

# Uji backend (T126)
uv run ruff check .
uv run pytest tests/unit
uv run pytest tests/integration

# Dari G:\TASI-2627-106\Apps\frontend (huruf drive BESAR, KT-40/KT-84; hentikan server lama di port 8000/5173 dulu)
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
npm.cmd run test:e2e                                       # demo-t0-t2, impor-t3, kbli-t4, benchmark-t4 (desktop & 390 px)
```

### Referensi wilayah Kemendagri Kabupaten Toba (KT-188, 15 Desember 2026)

Wilayah sintetis `99.99` (Desa Contoh A/A2/B) diganti wilayah Kemendagri Kabupaten Toba asli: 16 kecamatan, 244 desa/kelurahan, dari `data/reference/wilayah_toba_kepmendagri_2025.csv`. Sumber, checksum, dan status verifikasinya ada di [data/reference/README.md](data/reference/README.md). Pemuatan dilakukan lewat perintah internal; tidak ada peran admin dan tidak ada halaman unggah. Usaha, NIK, telepon, dan alamat seed tetap rekaan.

```powershell
# Dari G:\TASI-2627-106\Apps\backend (terbukti 15 Des 2026 pada basis data umkm)
uv run python -m app.services.wilayah_ingest --file ..\data\reference\wilayah_toba_kepmendagri_2025.csv   # 16 kecamatan, 231 desa, 13 kelurahan; diulang -> "sudah dimuat"
uv run python -m app.seed --reset                                                                          # memuat wilayah yang sama (idempoten), 4 akun, 8 usaha
```

### Hasil uji aplikasi (10 Desember 2026, data sintetis + kamus resmi)

- `uv run ruff check .`: hanya 1 `I001` pra-ada di `tests/unit/test_row_evaluation.py` (berkas tidak disentuh).
- `uv run pytest tests/unit`: **637/637 lulus** (termasuk `test_openapi_contract.py` 12/12).
- `uv run pytest tests/integration` (Laragon PostgreSQL `17.12`, `umkm_test`): **560 lulus, 20 skip** (`test_vector_parity.py` skip karena ekstensi `vector` tidak tersedia di Laragon). Mencakup `test_benchmark_log_privacy.py` (1/1), seluruh uji fitur 001–002 (termasuk akses lintas desa `test_access_village.py` 36/36, `test_import_access.py` 31/31), serta akses KBLI/benchmark 003 (`test_kbli_access.py` 9/9 — operator desa A vs desa B vs tanpa desa identik tanpa data usaha; `test_benchmark_access.py` 6/6 — 401/403/404).
- Dari `G:\TASI-2627-106\Apps\frontend`: `npm.cmd run typecheck` dan `npm.cmd run build` (150 modul) lulus; `npm.cmd run test` (Vitest): **126/126 lulus** (13 berkas); `npm.cmd run test:e2e`: **12/12 lulus** (`benchmark-t4`, `demo-t0-t2`, `impor-t3`, `kbli-t4` pada desktop dan `390 px`, 3 menit 49 detik). Setelah E2E, `uv run python -m app.seed --reset` dijalankan ulang.
- Perintah `quickstart.md` §2 dan §6 (`sample`): semua berhasil (`kbli_pdf_check sample` menghasilkan `Apps/data/reference-local/lembar_periksa_kbli.json` berisi 30 entri terstrata, diabaikan Git).

Semua hasil di atas adalah **pengujian perangkat lunak**, bukan evaluasi penelitian RQ1–RQ3. Semua run benchmark memakai **adapter simulasi** dan **manifest sintetis**, dan **tidak menghasilkan angka penelitian atau model pemenang**.

### Belum diuji dan ketergantungan terbuka tahap T4

- **Gladi manual peramban** skenario 1–19 `quickstart.md` §4 (T128): **BELUM DIUJI**.
- ⏳ **Uji kesetaraan `pgvector` pada Docker Compose** (`test_vector_parity.py`): **BELUM DIUJI** (20 kueri di-skip pada Laragon; perlu `docker compose up -d db` dengan `pgvector/pgvector:0.8.1-pg17`).
- ⏳ **Pencocokan 30 entri kamus terhadap PDF BPS oleh pemeriksa manusia** (`kbli_pdf_check record`): **BELUM DILAKUKAN**; status kamus tetap `BELUM_DICOCOKKAN`.
- ⏳ **Model embedding multibahasa dan model LLM (open-weight lokal / proprietary)**, kredensial, GPU/API, dan tarif bertanggal (`Apps/experiments/configs/tarif-model.json` masih kosong).
- ⏳ **Gold standard 100 record pengembangan + daftar 400 ID uji resmi** (split belum dikunci tim) dan peta singkatan `teks-v1` (masih kosong).
- ⏳ **Pedoman KBLI dari DKUKMPP** (glosarium P2a, aturan pengodean KBLI, padanan klaster — ketiga aturan dinas berstatus `MENUNGGU_DOKUMEN_DINAS`).
- ⏳ **Pencocokan referensi wilayah dengan lampiran resmi Kepmendagri 300.2.2-2138/2025**: wilayah Kabupaten Toba (16 kecamatan, 244 desa/kelurahan) sudah dimuat sejak 15 Des 2026 dari kompilasi sekunder `wilayah.sql` (KT-188, `data/reference/README.md`), **BELUM DICOCOKKAN** dengan lampiran resmi atau dikonfirmasi DKUKMPP.
- Tetap berlaku dari T3: **data asli dinas tidak boleh diimpor** sebelum pemusnahan snapshot FR-033 dibangun dan diuji (KT-81).
