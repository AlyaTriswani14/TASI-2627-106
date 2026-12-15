// Pratinjau halaman Antrean Verifikasi KBLI Staf Dinas (antrean_verifikasi_kbli_staf_dinas).
// Menampilkan struktur antrean (7 kolom) & panel keputusan (5 kolom) dengan catatan backend Tahap T5.
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { IconMenuBook } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { BackendPendingBanner } from "./BackendPendingBanner";

export function VerificationQueuePreviewPage() {
  return (
    <section className="page">
      <PageHeader
        title="Antrean verifikasi KBLI"
        description="Pemeriksaan staf dinas atas usaha dengan status PERLU_VERIFIKASI, kode tidak valid, atau skor konsistensi di bawah ambang τ."
      />

      <BackendPendingBanner
        stage="T5"
        featureRef="Fitur 004 (Gerbang Seminar TA 1)"
        requirementIds="KF-04, KF-05, KNF-04"
        summary="Tampilan dua kolom antrean verifikasi KBLI mengikuti sistem desain DKUKMPP Toba. Seluruh kontrol keputusan dinonaktifkan sementara karena pipeline standardisasi terintegrasi dan antrean verifikasi masuk Tahap T5."
        pendingItems={[
          "Job standardisasi asynchronous pasca simpan/impor (POST /api/businesses/{id}/standardizations, GET /api/jobs/{id}) agar data tetap tersimpan walau LLM gagal.",
          "Validator server terhadap kamus KBLI 2025 & kandidat retrieval (P1/P2a/P2b), serta skor konsistensi 5 sampel pada temperatur > 0 dan ambang τ.",
          "Endpoint GET /api/verifications & POST /api/verifications/{id}/decisions (Setujui, Koreksi dari kamus resmi, atau Minta perbaikan) dengan pencatatan audit dan penolakan konflik revisi.",
        ]}
      />

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-3 lg:col-span-7">
          <Card padding="compact" className="grid gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="m-0 font-headline text-base font-semibold text-ink">Daftar Antrean Kasus</h2>
              <span className="inline-flex items-center rounded-full bg-warning-bg px-2.5 py-0.5 text-xs font-semibold text-warning tabular-nums">
                0 kasus (menunggu T5)
              </span>
            </div>
            <label className="toolbar-item" htmlFor="preview-queue-reason">
              <span>Alasan penandaan</span>
              <select id="preview-queue-reason" name="reason" disabled value="">
                <option value="">Semua kasus bertanda (menunggu backend T5)</option>
              </select>
            </label>
          </Card>

          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Pratinjau daftar kasus antrean verifikasi KBLI</caption>
              <thead>
                <tr>
                  <th scope="col">Nama Usaha &amp; Desa</th>
                  <th scope="col">KBLI Disarankan</th>
                  <th scope="col">Skor</th>
                  <th scope="col">Tanggal Masuk</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td data-label="Nama Usaha & Desa" className="cell-primary text-muted">
                    Belum ada antrean (menunggu T5)
                  </td>
                  <td data-label="KBLI Disarankan" className="font-mono text-muted">
                    —
                  </td>
                  <td data-label="Skor" className="font-mono text-muted">
                    —
                  </td>
                  <td data-label="Tanggal Masuk" className="text-muted">
                    —
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <Card as="section" padding="normal" className="flex min-w-0 flex-col gap-4 lg:col-span-5">
          <header className="border-b border-line-soft pb-3">
            <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold tracking-wide text-muted uppercase">
                Panel Keputusan Staf Dinas
              </span>
              <span className="simulasi-label">Menunggu backend T5</span>
            </div>
            <h2 className="m-0 font-headline text-lg font-semibold text-ink">
              Pilih kasus dari antrean untuk meninjau KBLI
            </h2>
          </header>

          <div className="grid grid-cols-1 gap-3 rounded-[var(--radius-control)] border border-line-soft bg-canvas p-4 sm:grid-cols-2">
            <div>
              <p className="m-0 text-xs font-semibold text-muted">Teks Usaha Tersamar (Payload LLM)</p>
              <p className="mt-1 mb-0 text-sm text-ink">—</p>
            </div>
            <div>
              <p className="m-0 text-xs font-semibold text-muted">Skor Konsistensi (5 Sampel)</p>
              <p className="mt-1 mb-0 font-mono text-sm font-semibold text-subtle">— / 5</p>
            </div>
            <div>
              <p className="m-0 text-xs font-semibold text-muted">KBLI Disarankan Model</p>
              <p className="mt-1 mb-0 font-mono text-sm font-semibold text-subtle">—</p>
            </div>
            <div>
              <p className="m-0 text-xs font-semibold text-muted">Alasan Model</p>
              <p className="mt-1 mb-0 text-sm text-muted">Belum tersedia — menunggu backend T5.</p>
            </div>
          </div>

          <div>
            <h3 className="mt-0 mb-1.5 text-sm font-semibold text-ink">Uraian &amp; Struktur Klasifikasi KBLI</h3>
            <p className="m-0 text-sm text-muted">
              Saat kasus dipilih di Tahap T5, panel ini menampilkan uraian resmi BPS, jalur hierarki kategori sampai kelompok 5 digit, serta kandidat hasil retrieval BM25 + embedding.
            </p>
          </div>

          <div className="field mb-0">
            <label htmlFor="preview-decision-reason">Alasan keputusan verifikator</label>
            <textarea
              id="preview-decision-reason"
              name="decision_reason"
              rows={2}
              disabled
              placeholder="Catatan alasan persetujuan, koreksi kode, atau permintaan perbaikan ke operator desa (aktif di T5)..."
            />
          </div>

          <div className="flex flex-col gap-2 border-t border-line-soft pt-3">
            <button type="button" className="w-full" disabled>
              Setujui Kode Disarankan
            </button>
            <button type="button" className="button-secondary w-full" disabled>
              Ganti dengan Kode Lain
            </button>
            <button type="button" className="button-secondary w-full" disabled>
              Kembalikan ke Operator Desa
            </button>
            <Link className="button-secondary w-full gap-1.5 text-sm" to="/referensi/kbli">
              <IconMenuBook className="h-4 w-4" />
              <span>Cek Kamus KBLI 2025</span>
            </Link>
          </div>
        </Card>
      </div>
    </section>
  );
}
