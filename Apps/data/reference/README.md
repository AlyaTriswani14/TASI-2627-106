# Data referensi prototipe

Folder ini menyimpan referensi resmi berversi yang dimuat ke basis data lewat perintah internal. Aplikasi tidak memanggil layanan luar untuk referensi ini saat berjalan.

| Berkas | Isi | Dilacak Git | Dimuat oleh |
| --- | --- | --- | --- |
| `Kamus_KBLI_2025.xlsx` | Kamus KBLI 2025 (Peraturan BPS Nomor 7 Tahun 2025) | Ya | `app.services.standardization.kbli_ingest` |
| `wilayah.sql` | Kompilasi kode wilayah seluruh Indonesia (bahan mentah, ±2,9 MB) | Belum diputuskan | Tidak dimuat langsung |
| `wilayah_toba_kepmendagri_2025.csv` | Kecamatan dan desa/kelurahan Kabupaten Toba (kode `12.12`) | Ya | `app.services.wilayah_ingest` |

## Referensi wilayah Kabupaten Toba

### Sumber

- **Dasar hukum:** Keputusan Menteri Dalam Negeri Nomor 300.2.2-2138 Tahun 2025 tentang Pemberian dan Pemutakhiran Kode, Data Wilayah Administrasi Pemerintahan, dan Pulau.
- **Bahan yang dipakai:** `wilayah.sql`, kompilasi oleh cahya dsn dengan lisensi MIT. Kepala berkasnya menyatakan "Data Kode Wilayah sesuai Kepmendagri No 300.2.2-2138 Tahun 2025". Tanggal pembuatan berkas 2025-05-25, terakhir diubah 2026-02-13.
- **SHA-256 `wilayah.sql`:** `c4c3396d9380d4edee072af1d9dff83573b574d7cd00a6562cf82e200e954031`
- **SHA-256 `wilayah_toba_kepmendagri_2025.csv`:** `abe2d0a858c6836fc623945644ba5aeba8a9fc17924a3f91935cdb5d8642de8c`

### Perbedaan dengan wilayah sebelumnya

Sampai 15 Desember 2026, prototipe hanya memakai wilayah **sintetis**: kode `99.99`, dua kecamatan ("Kecamatan Contoh Satu/Dua"), dan tiga desa ("Desa Contoh A/A2/B"). Sejak tanggal itu, seed dan uji memakai wilayah Kabupaten Toba yang asli, supaya data wilayah bisa divalidasi bersama dinas.

| Hal | Sebelumnya (sintetis) | Sekarang |
| --- | --- | --- |
| Kecamatan | 2 rekaan | 16 kecamatan Kabupaten Toba |
| Desa/kelurahan | 3 rekaan | 244 (231 desa, 13 kelurahan) |
| Kode | `99.99.xx[.xxxx]` | Kode Kemendagri `12.12.xx.xxxx` |
| Penanda versi | `is_example = true` | `is_example = false`, sumber dan checksum tercatat |

Desa yang dipakai seed dan uji sebagai pengganti desa contoh:

| Peran dalam uji | Sebelumnya | Sekarang |
| --- | --- | --- |
| Desa A (punya operator) | `99.99.01.2001` Desa Contoh A | `12.12.01.2003` Hutanamora, Kec. Balige |
| Desa A2 (kecamatan sama, tanpa operator) | `99.99.01.2002` Desa Contoh A2 | `12.12.01.2006` Matio, Kec. Balige |
| Desa B (kecamatan lain) | `99.99.02.2001` Desa Contoh B | `12.12.02.2003` Sintong Marnipi, Kec. Laguboti |

Hanya wilayahnya yang asli. Usaha, nama pengusaha, NIK (berawalan `0999`), telepon (`0800`), dan alamat di seed tetap **rekaan**.

### Isi CSV

Format: UTF-8 tanpa BOM, pemisah koma, satu baris per desa/kelurahan.

| Kolom | Contoh | Keterangan |
| --- | --- | --- |
| `kode_kecamatan` | `12.12.01` | Kode kecamatan Kemendagri |
| `nama_kecamatan` | `Balige` | Nama tanpa awalan "Kecamatan" |
| `kode_desa` | `12.12.01.2003` | Kode desa/kelurahan Kemendagri, diawali kode kecamatannya |
| `nama_desa` | `Hutanamora` | Nama tanpa awalan "Desa"/"Kelurahan" |
| `jenis` | `Desa` | `Kelurahan` bila digit pertama kode desa `1`, `Desa` bila `2`. **Diturunkan** dari kode; tidak ada di `wilayah.sql` |

Jumlah per kecamatan: Balige 35, Laguboti 23, Silaen 23, Habinsaran 22, Pintu Pohan Meranti 7, Borbor 15, Porsea 17, Ajibata 10, Lumban Julu 12, Uluan 17, Sigumpar 10, Siantar Narumonda 14, Nassau 10, Tampahan 6, Bonatua Lunasi 12, Parmaksian 11. Kode kecamatan melompat dari `12.12.10` ke `12.12.19`; begitulah isi sumbernya.

### Cara CSV dibuat

Dari `wilayah.sql` diambil semua baris `INSERT` berkode `12.12.xx` dan `12.12.xx.xxxx` (261 baris berurutan: 1 kabupaten, 16 kecamatan, 244 desa/kelurahan). Setiap desa dipasangkan dengan kecamatan induknya dari awalan kode. Pemeriksaan saat pembuatan: tidak ada tanda kutip atau escape di dalam nama, tidak ada kode ganda, tidak ada desa tanpa kecamatan induk, semua nama ASCII, dan tidak ada spasi berlebih.

### Status verifikasi

**Belum dicocokkan dengan lampiran resmi Kepmendagri.** `wilayah.sql` adalah salinan sekunder. Sebelum dipakai sebagai acuan bersama dinas, cocokkan sampel kecamatan dan desa dengan lampiran resmi, atau minta konfirmasi DKUKMPP. Bila ditemukan perbedaan, perbaiki CSV lalu muat ulang. Checksum yang berubah membuat versi baru.

### Memuat ke basis data

Dari `Apps/backend/`:

```text
uv run python -m app.services.wilayah_ingest --file ..\data\reference\wilayah_toba_kepmendagri_2025.csv
```

- Isi CSV divalidasi dulu. Satu pelanggaran saja membuat seluruh berkas ditolak, dan tidak ada yang ditulis.
- Pemuatan idempoten per SHA-256: berkas yang sama dimuat lagi hanya menghasilkan pesan "sudah dimuat".
- Versi `WILAYAH` lama dinonaktifkan. Kecamatan dan desa yang kodenya sama dipindahkan ke versi baru beserta namanya, sedangkan kode yang tidak ada lagi di berkas tetap tersimpan pada versi lama dan tidak tampil di aplikasi.
- `uv run python -m app.seed --reset` memanggil pemuatan yang sama, jadi seed selalu memakai berkas ini.

Pemuatan dilakukan pengelola teknis. Tidak ada peran admin dan tidak ada halaman unggah. Staf dinas hanya melihat versi aktif.

### Memperbarui wilayah

Bila terbit Kepmendagri baru, atau dinas menemukan perbedaan (pemekaran, perubahan nama desa):

1. Siapkan sumber baru, lalu buat CSV baru dengan format yang sama. Beri nama sesuai tahun keputusan, misalnya `wilayah_toba_kepmendagri_2026.csv`.
2. Perbarui bagian Sumber dan checksum di README ini.
3. Muat dengan perintah di atas dan periksa data usaha yang memakai kode desa yang hilang atau berubah. Data lama tidak dipindahkan otomatis.
