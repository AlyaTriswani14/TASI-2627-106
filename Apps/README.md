# Prototipe Pendataan dan Standardisasi UMKM

Panduan pembangunan prototipe penelitian TASI-2627-106 untuk DKUKMPP Kabupaten Toba. Aplikasi membantu operator desa menghimpun data UMKM, memetakan jenis usaha ke KBLI 2025, dan menyerahkan keluaran yang perlu diperiksa kepada staf dinas.

**Status 29 November 2026:** fitur 001 tahap T1 (Fase 1–2: kerangka, basis data, seed sintetis, masuk/keluar, peran, pembatasan desa untuk baca) sudah dibangun dan diuji lewat API. Formulir tambah/ubah, ubah status, audit, draf, dan halaman daftar/detail UMKM (T2) belum dibuat.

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

Batas Fase 3: belum ada kejadian audit (T064–T069), penyimpanan kunci idempotensi (T070), peringatan duplikat (T072–T076), draf (Fase 6), dan halaman riwayat (`/umkm/:id/riwayat` masih "Halaman tidak ditemukan"). Pilihan formulir berlabel "contoh, menunggu konfirmasi dinas" dan atribut wajib "aturan sementara, menunggu keputusan dinas". Halaman daftar, detail, formulir, dan dialog status (T060–T063) diperiksa Julius di peramban pada desktop dan lebar 360 px (30 November 2026) mengikuti daftar pemeriksaan Fase 3: semua sesuai.
