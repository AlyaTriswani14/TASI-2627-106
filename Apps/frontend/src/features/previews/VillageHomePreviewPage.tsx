// Pratinjau halaman Beranda Operator Desa (desain Stitch: beranda_operator_desa_desa_lumban_silintong).
// Angka total usaha & daftar draf memakai data nyata T0–T4 (/api/businesses & /api/drafts);
// status verifikasi KBLI (T5) dan pengiriman batch ke dinas (T6) memakai slot kosong sampai backend siap.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { IconHistory, IconPlus } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import type { BusinessList, DraftList, DraftListItem } from "../businesses/types";
import { BackendPendingBanner } from "./BackendPendingBanner";

type CountState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; totalBusinesses: number; drafts: DraftListItem[] };

export function VillageHomePreviewPage() {
  const { state: auth, onUnauthenticated } = useAuth();
  const user = auth.status === "ready" ? auth.user : null;
  const [load, setLoad] = useState<CountState>({ status: "loading" });

  const loadData = useCallback(() => {
    setLoad({ status: "loading" });
    Promise.all([
      apiRequest<BusinessList>("/api/businesses?page=1&page_size=1"),
      apiRequest<DraftList>("/api/drafts"),
    ])
      .then(([businesses, drafts]) => {
        setLoad({
          status: "ready",
          totalBusinesses: businesses.total,
          drafts: drafts.items,
        });
      })
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({
          status: "error",
          message: err instanceof ApiError ? err.message : "Gagal memuat ringkasan desa.",
        });
      });
  }, [onUnauthenticated]);

  useEffect(loadData, [loadData]);

  const resumeUrl = (item: DraftListItem) =>
    item.business_id ? `/umkm/${item.business_id}/ubah?draftId=${item.id}` : `/umkm/baru?draftId=${item.id}`;

  return (
    <section className="page">
      <PageHeader
        title="Beranda pendataan desa"
        description={
          user?.village
            ? `Ringkasan pendataan UMKM ${user.village.name}, ${user.village.district_name}.`
            : "Ringkasan pendataan UMKM tingkat desa."
        }
        actions={
          <>
            <Link className="button-secondary" to="/umkm">
              Daftar usaha
            </Link>
            <Link className="button gap-1.5" to="/umkm/baru">
              <IconPlus className="h-4 w-4" />
              <span>Tambah usaha</span>
            </Link>
          </>
        }
      />

      <BackendPendingBanner
        stage="T5–T6"
        featureRef="Fitur 004–005"
        requirementIds="KF-04, KF-07"
        summary="Tata letak Beranda Pendataan Desa sudah mengikuti sistem desain DKUKMPP Toba. Total UMKM dan daftar draf di bawah membaca data nyata T0–T4; metrik KBLI dan pengiriman batch memakai slot kosong hingga backend T5–T6 diterapkan."
        pendingItems={[
          "Status pengodean KBLI terverifikasi & perlu verifikasi per usaha dari tabel standardization_runs (Tahap T5 / Gerbang Seminar TA 1).",
          "Entitas collection_periods & village_submissions serta endpoint GET/POST /api/submissions untuk pelaporan batch desa ke dinas (Tahap T6).",
        ]}
      />

      {load.status === "error" ? (
        <div className="alert alert-error flex items-center justify-between gap-3" role="alert">
          <span>{load.message}</span>
          <button type="button" className="button-secondary text-sm" onClick={loadData}>
            Coba lagi
          </button>
        </div>
      ) : null}

      <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card padding="compact">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Total UMKM Tercatat</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-primary tabular-nums">
            {load.status === "ready" ? load.totalBusinesses.toLocaleString("id-ID") : load.status === "loading" ? "…" : "—"}
          </p>
          <span className="text-xs text-muted">Data nyata server (T0–T4)</span>
        </Card>

        <Card padding="compact">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Draf Belum Dikirim Final</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-ink tabular-nums">
            {load.status === "ready" ? load.drafts.length.toLocaleString("id-ID") : load.status === "loading" ? "…" : "—"}
          </p>
          <span className="text-xs text-muted">Draf tersimpan di server (T2)</span>
        </Card>

        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">KBLI Terverifikasi</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Belum tersedia — menunggu backend T5</span>
        </Card>

        <Card padding="compact" className="bg-surface-low/60">
          <p className="mt-0 mb-1 text-xs font-semibold text-muted">Perlu Verifikasi KBLI</p>
          <p className="mt-0 mb-1 font-headline text-2xl font-bold text-subtle tabular-nums">—</p>
          <span className="text-xs text-muted">Belum tersedia — menunggu backend T5</span>
        </Card>
      </div>

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
        <Card as="section" padding="compact" className="lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-line-soft pb-2.5">
            <h2 className="m-0 font-headline text-base font-semibold text-ink">Draf Belum Terkirim</h2>
            <Link className="text-sm font-semibold text-brand no-underline hover:underline" to="/draf">
              Kelola semua draf →
            </Link>
          </div>
          {load.status === "loading" ? (
            <p className="m-0 text-sm text-muted">Memuat daftar draf…</p>
          ) : load.status === "ready" && load.drafts.length === 0 ? (
            <p className="m-0 text-sm text-muted">Tidak ada draf yang tertunda saat ini.</p>
          ) : load.status === "ready" ? (
            <ul className="m-0 grid list-none gap-2.5 p-0">
              {load.drafts.slice(0, 5).map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-control)] border border-line-soft bg-canvas px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="m-0 truncate text-sm font-semibold text-ink">{item.label}</p>
                    <p className="m-0 text-xs text-muted">
                      {item.business_id ? "Perubahan data" : "Usaha baru"} · Diperbarui {formatWib(item.updated_at)}
                    </p>
                  </div>
                  <Link className="button-secondary text-xs" to={resumeUrl(item)}>
                    Lanjutkan
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="m-0 text-sm text-muted">—</p>
          )}
        </Card>

        <Card as="section" padding="compact" className="flex flex-col gap-3 lg:col-span-5">
          <div className="border-b border-line-soft pb-2.5">
            <h2 className="m-0 font-headline text-base font-semibold text-ink">Status Pengiriman Terakhir</h2>
          </div>
          <dl className="m-0 grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-muted">Periode Aktif</dt>
              <dd className="m-0 font-semibold text-subtle">—</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Kode Batch Terakhir</dt>
              <dd className="m-0 font-mono font-semibold text-subtle">—</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Waktu Kirim</dt>
              <dd className="m-0 font-semibold text-subtle">—</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Status Verifikasi Dinas</dt>
              <dd className="m-0 font-semibold text-subtle">Menunggu T6</dd>
            </div>
          </dl>
          <div className="flex flex-col gap-2 border-t border-line-soft pt-3">
            <button type="button" className="w-full" disabled>
              Kirim Batch ke Dinas (T6)
            </button>
            <Link className="button-secondary w-full gap-2 text-sm" to="/riwayat-pengiriman">
              <IconHistory className="h-4 w-4" />
              <span>Lihat Pratinjau Riwayat Pengiriman</span>
            </Link>
          </div>
        </Card>
      </div>
    </section>
  );
}
