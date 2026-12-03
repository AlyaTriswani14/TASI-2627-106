// Halaman pemberitahuan rekap untuk peran pimpinan pada fitur 001 (FR-005, US5, T093).
// Tidak memanggil API data usaha; rekapitulasi agregat tersedia di fitur 005.
import { PageHeader } from "../../components/PageHeader";

export function SummaryNoticePage() {
  return (
    <section className="page-narrow">
      <PageHeader
        title="Rekapitulasi"
        description="Ringkasan agregat data UMKM Kabupaten Toba."
      />
      <div className="card panel" role="status">
        <h2>Rekapitulasi tersedia pada tahap berikutnya</h2>
        <p>
          Halaman rekapitulasi agregat, status pengiriman desa, dan ringkasan eksekutif tersedia pada fitur 005. Pada tahap pendataan awal ini, akun pimpinan hanya dapat mengakses halaman pemberitahuan ini.
        </p>
      </div>
    </section>
  );
}
