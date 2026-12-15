// Halaman pemberitahuan & pratinjau Ringkasan Eksekutif Pimpinan pada fitur 001–003 (FR-005, US5, T093, KT-190).
// Tidak memanggil API data usaha individual; rekapitulasi agregat dan SAW tersedia di fitur 005 (T6).
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { IconDownload, IconMenuBook } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { BackendPendingBanner } from "../previews/BackendPendingBanner";

export function SummaryNoticePage() {
  return (
    <section className="page">
      <PageHeader
        title="Ringkasan eksekutif UMKM Toba"
        description="Rekapitulasi capaian pendataan, sebaran KBLI 2025, dan rekomendasi prioritas pembinaan untuk pimpinan DKUKMPP."
        actions={
          <>
            <button type="button" className="button-secondary gap-1.5" disabled>
              <IconDownload className="h-4 w-4" />
              <span>Unduh Ringkasan (Menunggu T6)</span>
            </button>
            <Link className="button gap-1.5" to="/referensi/kbli">
              <IconMenuBook className="h-4 w-4" />
              <span>Penjelajah KBLI 2025</span>
            </Link>
          </>
        }
      />

      <BackendPendingBanner
        stage="T6"
        featureRef="Fitur 005"
        requirementIds="KF-07, KF-08, KF-09"
        summary="Halaman rekapitulasi agregat, status pengiriman desa, dan ringkasan eksekutif tersedia pada fitur 005. Pada tahap pendataan awal ini, akun pimpinan menampilkan pratinjau tata letak berslot kosong tanpa angka rekaan serta penjelajah KBLI 2025."
        pendingItems={[
          "Endpoint GET /api/summary & GET /api/submissions untuk agregat total UMKM per wilayah/klaster dan kepatuhan pengiriman desa.",
          "Endpoint GET /api/ranking-runs untuk menampilkan ringkasan kandidat prioritas pembinaan hasil SAW beserta bobot kebijakan yang ditetapkan.",
          "Endpoint GET /api/exports untuk pengunduhan ringkasan laporan eksekutif.",
        ]}
      />

      <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Total UMKM Kabupaten Toba</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Menunggu endpoint /api/summary (T6)</span>
        </Card>
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Cakupan Desa Mengirim</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">— / 244</p>
          <span className="text-xs text-muted">Menunggu /api/submissions (T6)</span>
        </Card>
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Terkode KBLI 2025</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Menunggu standardisasi T5</span>
        </Card>
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Kandidat Prioritas Pembinaan</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Menunggu /api/ranking-runs (T6)</span>
        </Card>
      </div>

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
        <Card as="section" padding="compact" className="lg:col-span-6">
          <h2 className="mt-0 mb-2 font-headline text-base font-semibold text-ink">
            Kesiapan Pendataan per Kecamatan
          </h2>
          <div className="rounded-[var(--radius-control)] border border-dashed border-line bg-surface-low p-6 text-center text-sm text-muted">
            Ringkasan progres 16 kecamatan (231 desa + 13 kelurahan) belum tersedia — menunggu backend Fitur 005 (Tahap T6).
          </div>
        </Card>

        <Card as="section" padding="compact" className="lg:col-span-6">
          <h2 className="mt-0 mb-2 font-headline text-base font-semibold text-ink">
            Rekomendasi Prioritas Pembinaan
          </h2>
          <div className="rounded-[var(--radius-control)] border border-dashed border-line bg-surface-low p-6 text-center text-sm text-muted">
            Daftar pertimbangan pembinaan berbasis metode SAW dan kuota kecamatan belum tersedia — menunggu backend Fitur 005 (Tahap T6).
          </div>
        </Card>
      </div>
    </section>
  );
}
