// Pratinjau halaman Rekapitulasi Data UMKM per Wilayah & KBLI (menggabungkan layar
// rekapitulasi_data_umkm_per_wilayah_kbli & dashboard_rekapitulasi_pemeringkatan_saw).
// Total UMKM dan daftar kecamatan membaca data nyata T0–T4; agregat KBLI/klaster memakai slot kosong (T6).
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { IconDownload, IconLeaderboard } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { ApiError, apiRequest } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import type { BusinessList } from "../businesses/types";
import { BackendPendingBanner } from "./BackendPendingBanner";

interface RegionItem {
  code: string;
  name: string;
}

type TabKey = "wilayah" | "klaster" | "skala";

export function RecapPreviewPage() {
  const { onUnauthenticated } = useAuth();
  const [tab, setTab] = useState<TabKey>("wilayah");
  const [districtCode, setDistrictCode] = useState("");
  const [districts, setDistricts] = useState<RegionItem[]>([]);
  const [totalBusinesses, setTotalBusinesses] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadBase = useCallback(() => {
    setError(null);
    Promise.all([
      apiRequest<BusinessList>("/api/businesses?page=1&page_size=1"),
      apiRequest<{ items: RegionItem[] }>("/api/reference/districts"),
    ])
      .then(([biz, dist]) => {
        setTotalBusinesses(biz.total);
        setDistricts(dist.items);
      })
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setError(err instanceof ApiError ? err.message : "Gagal memuat data awal rekapitulasi.");
      });
  }, [onUnauthenticated]);

  useEffect(loadBase, [loadBase]);

  const tabClass = (key: TabKey) =>
    tab === key
      ? "rounded-[var(--radius-control)] border border-primary bg-primary px-3.5 py-2 text-sm font-semibold text-white"
      : "rounded-[var(--radius-control)] border border-line bg-surface px-3.5 py-2 text-sm font-semibold text-ink hover:bg-surface-low";

  const selectedDistrictName = districtCode
    ? districts.find((d) => d.code === districtCode)?.name ?? "—"
    : "Belum tersedia (menunggu backend T6)";

  return (
    <section className="page">
      <PageHeader
        title="Rekapitulasi data UMKM"
        description="Sebaran UMKM Kabupaten Toba menurut wilayah kecamatan/desa, klaster KBLI 2025, skala usaha PP 7/2021, dan kepatuhan pengiriman desa."
        actions={
          <>
            <Link className="button-secondary gap-1.5" to="/pemeringkatan-saw">
              <IconLeaderboard className="h-4 w-4" />
              <span>Pemeringkatan SAW</span>
            </Link>
            <Link className="button-secondary gap-1.5" to="/ekspor">
              <IconDownload className="h-4 w-4" />
              <span>Ekspor Data</span>
            </Link>
          </>
        }
      />

      <BackendPendingBanner
        stage="T6"
        featureRef="Fitur 005"
        requirementIds="KF-07"
        summary="Tata letak dashboard dan tab rekapitulasi mengikuti sistem desain DKUKMPP Toba. Jumlah total UMKM dan daftar 16 kecamatan berasal dari data nyata T0–T4; agregat terkode KBLI, padanan klaster, dan status pengiriman desa menunggu backend T5–T6."
        pendingItems={[
          "Endpoint GET /api/summary dengan filter kecamatan, desa, periode, status operasional, golongan pokok/KBLI, klaster, dan skala usaha.",
          "Tabel padanan KBLI ke klaster pembinaan yang disepakati bersama DKUKMPP (tanpa mengarang padanan dari nama usaha).",
          "Integrasi daftar desa sasaran per periode (collection_periods & village_submissions) agar status desa 'belum mengirim' dapat ditampilkan akurat.",
        ]}
      />

      {error ? (
        <div className="alert alert-error flex items-center justify-between gap-3" role="alert">
          <span>{error}</span>
          <button type="button" className="button-secondary text-sm" onClick={loadBase}>
            Coba lagi
          </button>
        </div>
      ) : null}

      <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card padding="compact">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Total UMKM Tercatat</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-primary tabular-nums">
            {totalBusinesses !== null ? totalBusinesses.toLocaleString("id-ID") : "…"}
          </p>
          <span className="text-xs text-muted">Data nyata server (T0–T4)</span>
        </Card>
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Sudah Terkode KBLI 2025</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Menunggu standardisasi T5</span>
        </Card>
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Perlu Verifikasi</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Menunggu antrean T5</span>
        </Card>
        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Desa Mengirim Periode Aktif</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">— / 244</p>
          <span className="text-xs text-muted">Menunggu periode pengiriman T6</span>
        </Card>
      </div>

      <Card padding="compact" className="mb-4 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Dimensi rekapitulasi">
          <button type="button" role="tab" aria-selected={tab === "wilayah"} className={tabClass("wilayah")} onClick={() => setTab("wilayah")}>
            Per Kecamatan &amp; Desa
          </button>
          <button type="button" role="tab" aria-selected={tab === "klaster"} className={tabClass("klaster")} onClick={() => setTab("klaster")}>
            Per Klaster KBLI
          </button>
          <button type="button" role="tab" aria-selected={tab === "skala"} className={tabClass("skala")} onClick={() => setTab("skala")}>
            Per Skala Usaha
          </button>
        </div>

        <label className="toolbar-item min-w-[14rem]" htmlFor="recap-district-filter">
          <span>Filter Kecamatan (Referensi Kemendagri)</span>
          <select
            id="recap-district-filter"
            name="district_code"
            value={districtCode}
            onChange={(e) => setDistrictCode(e.target.value)}
          >
            <option value="">Semua kecamatan ({districts.length})</option>
            {districts.map((d) => (
              <option key={d.code} value={d.code}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
      </Card>

      <div className="flex flex-col gap-5">
        <Card as="section" padding="compact">
          <h2 className="mt-0 mb-2 font-headline text-base font-semibold text-ink">Distribusi per Klaster Sektor</h2>
          <div className="rounded-[var(--radius-control)] border border-dashed border-line bg-surface-low p-5 text-center text-sm text-muted">
            Grafik &amp; proporsi klaster pembinaan belum tersedia — menunggu padanan KBLI resmi DKUKMPP dan endpoint <code className="font-mono">/api/summary</code> (Tahap T6).
          </div>
        </Card>

        <div className="table-wrap w-full">
          <table className="data-table">
            <caption className="visually-hidden">Pratinjau tabel rekapitulasi {tab}</caption>
            <thead>
              {tab === "wilayah" ? (
                <tr>
                  <th scope="col">Kecamatan</th>
                  <th scope="col">Desa Mengirim</th>
                  <th scope="col">Total UMKM</th>
                  <th scope="col">Terverifikasi KBLI</th>
                  <th scope="col">Usaha Mikro / Kecil</th>
                  <th scope="col">Status Wilayah</th>
                </tr>
              ) : tab === "klaster" ? (
                <tr>
                  <th scope="col">Klaster Pembinaan</th>
                  <th scope="col">Golongan Pokok KBLI</th>
                  <th scope="col">Total UMKM</th>
                  <th scope="col">Belum Terkode</th>
                </tr>
              ) : (
                <tr>
                  <th scope="col">Skala Usaha (PP 7/2021)</th>
                  <th scope="col">Menurut Modal</th>
                  <th scope="col">Menurut Penjualan</th>
                  <th scope="col">Belum Dapat Ditentukan</th>
                </tr>
              )}
            </thead>
            <tbody>
              {tab === "wilayah" ? (
                <tr>
                  <td data-label="Kecamatan" className="cell-primary text-muted">
                    {selectedDistrictName}
                  </td>
                  <td data-label="Desa Mengirim" className="text-muted">
                    —
                  </td>
                  <td data-label="Total UMKM" className="text-muted">
                    —
                  </td>
                  <td data-label="Terverifikasi KBLI" className="text-muted">
                    —
                  </td>
                  <td data-label="Usaha Mikro / Kecil" className="text-muted">
                    —
                  </td>
                  <td data-label="Status Wilayah" className="text-muted">
                    Menunggu T6
                  </td>
                </tr>
              ) : tab === "klaster" ? (
                <tr>
                  <td data-label="Klaster Pembinaan" className="cell-primary text-muted">
                    Belum tersedia (menunggu backend T6)
                  </td>
                  <td data-label="Golongan Pokok KBLI" className="text-muted">
                    —
                  </td>
                  <td data-label="Total UMKM" className="text-muted">
                    —
                  </td>
                  <td data-label="Belum Terkode" className="text-muted">
                    —
                  </td>
                </tr>
              ) : (
                <tr>
                  <td data-label="Skala Usaha (PP 7/2021)" className="cell-primary text-muted">
                    Belum tersedia (menunggu backend T6)
                  </td>
                  <td data-label="Menurut Modal" className="text-muted">
                    —
                  </td>
                  <td data-label="Menurut Penjualan" className="text-muted">
                    —
                  </td>
                  <td data-label="Belum Dapat Ditentukan" className="text-muted">
                    —
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
