// Pratinjau halaman Ekspor Data Format Baku (desain Stitch: ekspor_data_format_baku).
// Tata letak dua kolom: pengaturan ekspor di kiri, pratinjau struktur kolom baku di kanan.
import { useState } from "react";
import { Card } from "../../components/Card";
import { IconDownload } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { BackendPendingBanner } from "./BackendPendingBanner";

const STANDARD_EXPORT_COLUMNS = [
  { col: "id_usaha", label: "ID Internal Usaha (tanpa memakai No Excel / NIK sebagai kunci)" },
  { col: "kecamatan", label: "Kecamatan (referensi Kemendagri berversi)" },
  { col: "desa", label: "Desa / Kelurahan (referensi Kemendagri berversi)" },
  { col: "nama_usaha", label: "Nama Usaha" },
  { col: "jenis_usaha", label: "Jenis Usaha (teks asli)" },
  { col: "kode_kbli_final", label: "Kode KBLI 2025 Final (5 digit / golongan pokok)" },
  { col: "status_verifikasi", label: "Status Standardisasi & Keputusan Staf" },
  { col: "skala_usaha", label: "Skala Usaha PP 7/2021 (modal & penjualan tahunan)" },
  { col: "status_operasional", label: "Status Operasional (Aktif / Berhenti / Pindah)" },
  { col: "waktu_verifikasi", label: "Tanggal Verifikasi Terakhir (WIB)" },
];

export function ExportPreviewPage() {
  const [exportKind, setExportKind] = useState<"umkm" | "rekap" | "saw">("umkm");

  return (
    <section className="page">
      <PageHeader
        title="Ekspor data format baku"
        description="Unduh data UMKM terstandardisasi, rekapitulasi wilayah, atau hasil pemeringkatan SAW sesuai filter dan snapshot periode."
      />

      <BackendPendingBanner
        stage="T6"
        featureRef="Fitur 005"
        requirementIds="KF-09"
        summary="Halaman ini menampilkan pengaturan berkas ekspor dan pratinjau struktur kolom baku sesuai sistem desain DKUKMPP Toba. Pengunduhan berkas dinonaktifkan hingga endpoint ekspor pada Tahap T6 diterapkan."
        pendingItems={[
          "Endpoint POST/GET /api/exports untuk menghasilkan berkas .xlsx/.csv sesuai filter dan hak akses peran.",
          "Penyamaan snapshot filter antara dashboard rekapitulasi (/api/summary) dan berkas ekspor.",
          "Pencatatan kejadian ekspor ke tabel audit_events serta pemisahan ekspor pseudonim untuk alat penelitian.",
        ]}
      />

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
        <Card as="section" padding="normal" className="flex flex-col gap-4 lg:col-span-5">
          <header className="border-b border-line-soft pb-2.5">
            <h2 className="m-0 font-headline text-base font-semibold text-ink">Pengaturan Berkas Ekspor</h2>
          </header>

          <div className="field mb-0">
            <label htmlFor="preview-export-kind">Jenis keluaran</label>
            <select
              id="preview-export-kind"
              value={exportKind}
              onChange={(e) => setExportKind(e.target.value as "umkm" | "rekap" | "saw")}
            >
              <option value="umkm">Data UMKM Terstandardisasi</option>
              <option value="rekap">Rekapitulasi per Wilayah &amp; Klaster</option>
              <option value="saw">Hasil Pemeringkatan SAW</option>
            </select>
          </div>

          <div className="field mb-0">
            <label htmlFor="preview-export-period">Periode / Snapshot</label>
            <select id="preview-export-period" disabled value="">
              <option value="">Menunggu tabel collection_periods (T6)</option>
            </select>
          </div>

          <div className="field mb-0">
            <label htmlFor="preview-export-format">Format berkas</label>
            <select id="preview-export-format" disabled value="xlsx">
              <option value="xlsx">Excel Format Baku (.xlsx)</option>
            </select>
          </div>

          <button type="button" className="w-full gap-2" disabled>
            <IconDownload className="h-4 w-4" />
            <span>
              {exportKind === "umkm"
                ? "Unduh Data UMKM (Menunggu T6)"
                : exportKind === "rekap"
                  ? "Unduh Rekapitulasi (Menunggu T6)"
                  : "Unduh Hasil SAW (Menunggu T6)"}
            </span>
          </button>
        </Card>

        <Card as="section" padding="normal" className="flex flex-col gap-3 lg:col-span-7">
          <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line-soft pb-2.5">
            <h2 className="m-0 font-headline text-base font-semibold text-ink">Pratinjau Struktur Kolom Baku</h2>
            <span className="text-xs font-semibold text-primary uppercase">{exportKind}</span>
          </header>
          <p className="m-0 text-xs text-muted">
            Struktur kolom yang direncanakan untuk keluaran format baku (kolom NIK, NIB, dan kode wilayah dijaga sebagai teks agar nol awal tetap utuh):
          </p>
          <ol className="m-0 grid list-decimal gap-1.5 pl-5 text-sm text-ink">
            {STANDARD_EXPORT_COLUMNS.map((item) => (
              <li key={item.col}>
                <code className="rounded bg-surface-low px-1.5 py-0.5 text-xs font-semibold text-primary">
                  {item.col}
                </code>{" "}
                — <span className="text-muted">{item.label}</span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </section>
  );
}
