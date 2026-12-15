// Pratinjau halaman Pemeringkatan Kandidat Pembinaan SAW (pemeringkatan_kandidat_pembinaan_saw).
// Menampilkan struktur kriteria, kuota kecamatan, dan tabel skor Vi tanpa bobot atau hasil rekaan.
import { Card } from "../../components/Card";
import { PageHeader } from "../../components/PageHeader";
import { BackendPendingBanner } from "./BackendPendingBanner";

const PROPOSAL_CRITERIA = [
  { code: "C1", name: "Kesesuaian sektor prioritas (KBLI/klaster)", direction: "Manfaat (Benefit)" },
  { code: "C2", name: "Status wirausaha pemula (lama usaha)", direction: "Menunggu aturan dinas" },
  { code: "C3", name: "Kesiapan legalitas (NIB, PIRT, Halal)", direction: "Manfaat (Benefit)" },
  { code: "C4", name: "Kesiapan produk & saluran pemasaran", direction: "Manfaat (Benefit)" },
  { code: "C5", name: "Riwayat pelatihan / pembinaan", direction: "Menunggu aturan dinas" },
];

export function SawRankingPreviewPage() {
  return (
    <section className="page">
      <PageHeader
        title="Pemeringkatan kandidat pembinaan"
        description="Perhitungan Simple Additive Weighting (SAW) berbasis bobot kebijakan DKUKMPP dan kuota per kecamatan."
      />

      <BackendPendingBanner
        stage="T6"
        featureRef="Fitur 005"
        requirementIds="KF-08"
        summary="Tampilan konfigurasi kriteria dan tabel rincian skor SAW mengikuti sistem desain DKUKMPP Toba. Tidak ada bobot contoh atau peringkat rekaan yang ditampilkan hingga konfigurasi dan endpoint SAW diterapkan pada Tahap T6."
        pendingItems={[
          "Entitas basis data ranking_configs & ranking_runs serta endpoint /api/ranking-configs dan /api/ranking-runs.",
          "Penetapan resmi indikator, arah manfaat/biaya, aturan normalisasi, bobot (Σ w_j = 1), kebijakan nilai hilang/seri, serta kuota per kecamatan dari DKUKMPP.",
          "Integrasi status kelengkapan data usaha dan catatan kandidat yang tergeser kuota kecamatan.",
        ]}
      />

      <div className="flex flex-col gap-5">
        <Card as="section" padding="compact" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line-soft pb-2.5">
            <div>
              <h2 className="m-0 font-headline text-base font-semibold text-ink">Konfigurasi Kriteria &amp; Kuota</h2>
              <p className="mt-1 mb-0 text-xs text-muted">
                Rumus: <code className="font-mono">V_i = Σ (w_j × r_ij)</code> dengan jumlah bobot = 1.
              </p>
            </div>
            <button type="button" disabled>
              Hitung Pemeringkatan SAW (Menunggu T6)
            </button>
          </div>

          <ul className="m-0 grid list-none grid-cols-1 gap-2.5 p-0 md:grid-cols-2">
            {PROPOSAL_CRITERIA.map((c) => (
              <li
                key={c.code}
                className="flex items-center justify-between gap-3 rounded-[var(--radius-control)] border border-line-soft bg-canvas px-3.5 py-2.5 text-sm"
              >
                <div className="min-w-0">
                  <span className="font-mono text-xs font-bold text-primary">{c.code}</span>{" "}
                  <span className="font-medium text-ink">{c.name}</span>
                  <span className="block text-xs text-muted">{c.direction}</span>
                </div>
                <span className="shrink-0 font-mono text-xs font-semibold text-subtle">w = —</span>
              </li>
            ))}
            <li className="field mb-0 justify-center rounded-[var(--radius-control)] border border-line-soft bg-canvas px-3.5 py-2.5">
              <label htmlFor="preview-saw-quota">Kuota kandidat per kecamatan</label>
              <input id="preview-saw-quota" name="quota_per_district" type="text" disabled value="Belum ditetapkan (menunggu T6)" />
            </li>
          </ul>
        </Card>

        <div className="flex flex-col gap-3">
          <div className="table-wrap w-full">
            <table className="data-table">
              <caption className="visually-hidden">Pratinjau tabel pemeringkatan kandidat pembinaan SAW</caption>
              <thead>
                <tr>
                  <th scope="col">Peringkat &amp; Nama Usaha</th>
                  <th scope="col">Desa / Kecamatan</th>
                  <th scope="col">KBLI</th>
                  <th scope="col">Rincian Kriteria</th>
                  <th scope="col">Skor Akhir</th>
                  <th scope="col">Status Kuota</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td data-label="Peringkat & Nama Usaha" className="cell-primary text-muted">
                    Belum ada hasil pemeringkatan (menunggu T6)
                  </td>
                  <td data-label="Desa / Kecamatan" className="text-muted">
                    —
                  </td>
                  <td data-label="KBLI" className="font-mono text-muted">
                    —
                  </td>
                  <td data-label="Rincian Kriteria" className="text-muted">
                    —
                  </td>
                  <td data-label="Skor Akhir" className="font-mono text-muted">
                    —
                  </td>
                  <td data-label="Status Kuota" className="text-muted">
                    —
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="m-0 text-xs text-muted">
            Catatan proposal: hasil pemeringkatan SAW merupakan daftar pertimbangan pembinaan, bukan keputusan penyaluran bantuan otomatis.
          </p>
        </div>
      </div>
    </section>
  );
}
