// Pratinjau halaman Riwayat Pengiriman Batch Desa (riwayat_pengiriman_batch_desa).
// Hanya struktur antarmuka dengan catatan bagian backend T6 yang belum diterapkan.
import { PageHeader } from "../../components/PageHeader";
import { BackendPendingBanner } from "./BackendPendingBanner";

export function VillageSubmissionsPreviewPage() {
  return (
    <section className="page">
      <PageHeader
        title="Riwayat pengiriman batch desa"
        back={{ to: "/beranda", label: "Kembali ke beranda desa" }}
        description="Catatan pengiriman data UMKM desa per periode pelaporan ke DKUKMPP Kabupaten Toba."
      />

      <BackendPendingBanner
        stage="T6"
        featureRef="Fitur 005"
        requirementIds="KF-07"
        summary="Halaman ini menampilkan struktur tabel riwayat pengiriman batch desa sesuai sistem desain DKUKMPP Toba. Data baris belum dapat dimuat karena modul periode pengiriman desa belum diterapkan di backend."
        pendingItems={[
          "Tabel basis data collection_periods & village_submissions (periode, desa sasaran, status pengiriman, jumlah record, waktu kirim).",
          "Endpoint GET /api/submissions untuk membaca riwayat pengiriman dan status verifikasi batch desa.",
          "Integrasi pelacakan waktu pengiriman desa sampai tersedia pada rekapitulasi (kebutuhan evaluasi RQ2).",
        ]}
      />

      <div className="toolbar card">
        <label className="toolbar-item" htmlFor="preview-sub-period">
          <span>Periode pengumpulan</span>
          <select id="preview-sub-period" name="period_id" disabled value="">
            <option value="">Semua periode (menunggu backend T6)</option>
          </select>
        </label>
        <label className="toolbar-item" htmlFor="preview-sub-status">
          <span>Status batch</span>
          <select id="preview-sub-status" name="batch_status" disabled value="">
            <option value="">Semua status</option>
          </select>
        </label>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <caption className="visually-hidden">Pratinjau struktur tabel riwayat pengiriman batch desa</caption>
          <thead>
            <tr>
              <th scope="col">Kode Batch</th>
              <th scope="col">Tanggal Kirim</th>
              <th scope="col">Jumlah UMKM</th>
              <th scope="col">Tanggal Verifikasi</th>
              <th scope="col">Status Batch</th>
              <th scope="col">Catatan Dinas</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td data-label="Kode Batch" className="cell-primary font-mono text-subtle">
                —
              </td>
              <td data-label="Tanggal Kirim" className="text-muted">
                —
              </td>
              <td data-label="Jumlah UMKM" className="text-muted">
                —
              </td>
              <td data-label="Tanggal Verifikasi" className="text-muted">
                —
              </td>
              <td data-label="Status Batch">
                <span className="inline-flex items-center whitespace-nowrap rounded-full border border-line-soft bg-surface-low px-2.5 py-0.5 text-xs font-semibold text-muted">
                  Menunggu T6
                </span>
              </td>
              <td data-label="Catatan Dinas" className="text-muted">
                Belum tersedia — menunggu backend Tahap T6.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
