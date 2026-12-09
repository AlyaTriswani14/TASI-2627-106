# Prototipe Pendataan dan Standardisasi UMKM

Panduan pembangunan prototipe penelitian TASI-2627-106 untuk DKUKMPP Kabupaten Toba. Aplikasi membantu operator desa menghimpun data UMKM, memetakan jenis usaha ke KBLI 2025, dan menyerahkan keluaran yang perlu diperiksa kepada staf dinas.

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
- Sinonim header berlabel contoh; kecocokannya dengan struktur workbook dinas belum diketahui. Referensi wilayah masih desa contoh `99.99…`, bukan referensi Kemendagri.
