// Daftar UMKM sesuai hak akses (FR-007, US1): pencarian nama, filter status, 20 per halaman,
// tampilan kosong/memuat/gagal/berhasil, label simulasi di setiap baris, kartu pada ponsel.
// Kata kunci pencarian tidak ditaruh di URL halaman (dapat berisi nama/NIK).
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ModalDialog } from "../../components/ModalDialog";
import { IconPlus } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { ScaleSummary } from "../../components/ScaleSummary";
import { SearchInputBox } from "../../components/SearchInputBox";
import { SimulasiLabel } from "../../components/SimulasiLabel";
import { StateView } from "../../components/StateView";
import { isBusinessSearchBusy } from "../../components/searchInputState";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { STATUS_LABELS, type BusinessList, type BusinessListItem, type OperationalStatus } from "./types";

interface RegionItem {
  code: string;
  name: string;
}

const PAGE_SIZE = 20;

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: BusinessList };

export function BusinessListPage() {
  const { state: auth, onUnauthenticated } = useAuth();
  const isOperator = auth.status === "ready" && auth.user?.role === "OPERATOR_DESA";
  const isStaff = auth.status === "ready" && auth.user?.role === "STAF_DINAS";
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<OperationalStatus | "">("");
  const [districtCode, setDistrictCode] = useState("");
  const [villageCode, setVillageCode] = useState("");
  const [districts, setDistricts] = useState<RegionItem[]>([]);
  const [villages, setVillages] = useState<RegionItem[]>([]);
  const [page, setPage] = useState(1);
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [refreshing, setRefreshing] = useState(false);
  const [selectedItem, setSelectedItem] = useState<BusinessListItem | null>(null);
  const hasReadyRef = useRef(false);
  const requestSeqRef = useRef(0);

  useEffect(() => {
    if (!isStaff) return;
    apiRequest<{ items: RegionItem[] }>("/api/reference/districts")
      .then((res) => setDistricts(res.items))
      .catch(() => setDistricts([]));
  }, [isStaff]);

  useEffect(() => {
    if (!isStaff || !districtCode) {
      setVillages([]);
      return;
    }
    apiRequest<{ items: RegionItem[] }>(
      `/api/reference/villages?district_code=${encodeURIComponent(districtCode)}`,
    )
      .then((res) => setVillages(res.items))
      .catch(() => setVillages([]));
  }, [isStaff, districtCode]);

  const fetchList = useCallback(() => {
    const seq = ++requestSeqRef.current;
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
    if (search.trim()) params.set("q", search.trim());
    if (status) params.set("status", status);
    if (isStaff && districtCode) params.set("district_code", districtCode);
    if (isStaff && villageCode) params.set("village_code", villageCode);
    if (hasReadyRef.current) {
      setRefreshing(true);
    } else {
      setLoad({ status: "loading" });
    }
    apiRequest<BusinessList>(`/api/businesses?${params}`)
      .then((data) => {
        if (seq !== requestSeqRef.current) return;
        hasReadyRef.current = true;
        setLoad({ status: "ready", data });
      })
      .catch((error: unknown) => {
        if (seq !== requestSeqRef.current) return;
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        hasReadyRef.current = false;
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat data." });
      })
      .finally(() => {
        if (seq === requestSeqRef.current) setRefreshing(false);
      });
  }, [page, search, status, isStaff, districtCode, villageCode, onUnauthenticated]);

  useEffect(fetchList, [fetchList]);

  function handleSearch(event: FormEvent) {
    event.preventDefault();
    setPage(1);
    setSearch(query);
  }

  function handleReset() {
    setQuery("");
    setSearch("");
    setStatus("");
    setDistrictCode("");
    setVillageCode("");
    setPage(1);
  }

  const hasFilters = Boolean(query.trim() || search.trim() || status || districtCode || villageCode);
  const isSearching = isBusinessSearchBusy(search, refreshing, load.status === "loading");
  const totalPages = load.status === "ready" ? Math.max(1, Math.ceil(load.data.total / PAGE_SIZE)) : 1;

  return (
    <section className="page">
      <PageHeader
        title="Daftar usaha"
        description={
          isOperator && auth.user?.village
            ? `Data UMKM binaan ${auth.user.village.name}${
                load.status === "ready"
                  ? hasFilters
                    ? ` • ${load.data.total} hasil sesuai filter`
                    : ` • ${load.data.total} usaha tercatat`
                  : ""
              }.`
            : `Usaha yang dapat Anda akses sesuai peran dan wilayah penugasan${
                load.status === "ready"
                  ? hasFilters
                    ? ` • ${load.data.total} hasil sesuai filter`
                    : ` • ${load.data.total} usaha tercatat`
                  : ""
              }.`
        }
        actions={
          isOperator ? (
            <>
              <Link className="button-secondary" to="/draf">
                Draf tersimpan
              </Link>
              <Link className="button gap-1.5" to="/umkm/baru">
                <IconPlus className="h-4 w-4" />
                <span>Tambah usaha</span>
              </Link>
            </>
          ) : null
        }
      />

      <form className="toolbar card" onSubmit={handleSearch} role="search">
        <SearchInputBox
          id="business-search"
          name="q"
          label="Cari nama pengusaha atau nama usaha"
          placeholder="Ketik nama pengusaha atau nama usaha…"
          maxLength={150}
          value={query}
          isSearching={isSearching}
          wrapperClassName="toolbar-search"
          onChange={setQuery}
          onClear={() => {
            setQuery("");
            if (search) {
              setPage(1);
              setSearch("");
            }
          }}
        />
        <label className="toolbar-item" htmlFor="business-status">
          <span>Status operasional</span>
          <select
            id="business-status"
            name="status"
            value={status}
            onChange={(e) => {
              setPage(1);
              setStatus(e.target.value as OperationalStatus | "");
            }}
          >
            <option value="">Semua status</option>
            {Object.entries(STATUS_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {isStaff ? (
          <>
            <label className="toolbar-item">
              <span>Kecamatan</span>
              <select
                value={districtCode}
                onChange={(e) => {
                  setPage(1);
                  setDistrictCode(e.target.value);
                  setVillageCode("");
                }}
              >
                <option value="">Semua kecamatan</option>
                {districts.map((d) => (
                  <option key={d.code} value={d.code}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="toolbar-item">
              <span>Desa</span>
              <select
                value={villageCode}
                disabled={!districtCode}
                onChange={(e) => {
                  setPage(1);
                  setVillageCode(e.target.value);
                }}
              >
                <option value="">Semua desa</option>
                {villages.map((v) => (
                  <option key={v.code} value={v.code}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
          </>
        ) : null}
        <div className="toolbar-actions">
          <button type="submit">Cari</button>
          {hasFilters ? (
            <button type="button" className="button-secondary" onClick={handleReset}>
              Reset
            </button>
          ) : null}
        </div>
        <div
          className="flex w-full flex-wrap items-center gap-1.5 border-t border-line-soft pt-2.5"
          role="group"
          aria-label="Filter cepat status operasional"
        >
          <span className="mr-1 text-xs font-semibold text-muted">Filter cepat:</span>
          {(
            [
              ["", "Semua"],
              ["AKTIF", "Aktif"],
              ["BERHENTI", "Berhenti"],
              ["PINDAH", "Pindah"],
            ] as const
          ).map(([code, label]) => {
            const active = status === code;
            return (
              <button
                key={code || "all"}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setPage(1);
                  setStatus(code);
                }}
                className={
                  active
                    ? "min-h-9 rounded-full border border-primary bg-primary px-3 py-1 text-xs font-semibold text-white"
                    : "min-h-9 rounded-full border border-line-soft bg-surface-low px-3 py-1 text-xs font-semibold text-muted hover:border-line hover:bg-surface hover:text-ink"
                }
              >
                {label}
              </button>
            );
          })}
        </div>
      </form>

      {load.status === "loading" ? <StateView state="loading" message="Memuat daftar usaha…" /> : null}
      {load.status === "error" ? <StateView state="error" message={load.message} onRetry={fetchList} /> : null}
      {load.status === "ready" && load.data.items.length === 0 ? (
        <StateView
          state="empty"
          message={
            search || status || districtCode || villageCode
              ? "Tidak ada usaha yang cocok dengan pencarian."
              : "Belum ada usaha."
          }
        />
      ) : null}
      {load.status === "ready" && load.data.items.length > 0 ? (
        <>
          <p className="muted result-count" aria-live="polite">
            {load.data.total} usaha ditemukan.{refreshing ? " Memperbarui…" : ""}
          </p>
          <div className="table-wrap">
            <table className="data-table business-table">
              <caption className="visually-hidden">Daftar usaha, halaman {page}</caption>
              <thead>
                <tr>
                  <th scope="col">Nama usaha</th>
                  <th scope="col">Pengusaha</th>
                  <th scope="col">Jenis usaha</th>
                  <th scope="col" className="col-desa">Desa</th>
                  <th scope="col">Status</th>
                  <th scope="col">Skala modal / penjualan</th>
                  <th scope="col" className="col-standardisasi">Standardisasi</th>
                  <th scope="col">Detail</th>
                </tr>
              </thead>
              <tbody>
                {load.data.items.map((item) => (
                  <tr key={item.id}>
                    <td data-label="Nama usaha" className="cell-primary">
                      <Link
                        className="inline-block font-semibold text-primary no-underline hover:text-brand hover:underline"
                        to={`/umkm/${item.id}`}
                      >
                        {item.business_name ?? "(tanpa nama usaha)"}
                      </Link>
                      {item.data_origin === "IMPOR" ? (
                        <span className="cell-sub">
                          {item.data_origin_label}
                          {item.import_incomplete ? " · data impor belum lengkap" : ""}
                        </span>
                      ) : null}
                    </td>
                    <td data-label="Pengusaha">{item.owner_name ?? "—"}</td>
                    <td data-label="Jenis usaha">{item.business_type_raw ?? "—"}</td>
                    <td data-label="Desa" className="col-desa">
                      <span>
                        {item.village_name}
                        <span className="cell-sub">{item.district_name}</span>
                      </span>
                    </td>
                    <td data-label="Status">
                      <span className={`status-badge status-${item.operational_status.toLowerCase()}`}>
                        {STATUS_LABELS[item.operational_status]}
                      </span>
                    </td>
                    <td data-label="Skala modal / penjualan">
                      <ScaleSummary scale={item.scale} compact />
                    </td>
                    <td data-label="Standardisasi" className="col-standardisasi">
                      <SimulasiLabel />
                    </td>
                    <td data-label="Detail">
                      <button
                        type="button"
                        className="button-secondary px-3 py-1.5 text-sm"
                        aria-label={`Lihat ringkasan detail ${item.business_name ?? item.owner_name ?? "usaha"}`}
                        onClick={() => setSelectedItem(item)}
                      >
                        Detail
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <nav className="pagination card" aria-label="Halaman">
            <button type="button" className="button-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Sebelumnya
            </button>
            <span>
              Halaman {page} dari {totalPages}
            </span>
            <button
              type="button"
              className="button-secondary"
              disabled={page >= totalPages}
              onClick={() => setPage(page + 1)}
            >
              Berikutnya
            </button>
          </nav>
        </>
      ) : null}
      {selectedItem ? (
        <ModalDialog
          labelledBy="business-popup-title"
          onClose={() => setSelectedItem(null)}
          maxWidthClass="max-w-[520px]"
          padding="none"
          zIndexClass="z-[120]"
        >
          <div className="flex items-start justify-between gap-3 border-b border-line-soft bg-canvas px-5 py-4">
            <div className="min-w-0 space-y-1.5">
              <h2 id="business-popup-title" className="m-0 font-headline text-lg font-semibold text-ink [overflow-wrap:anywhere]">
                {selectedItem.business_name ?? "(tanpa nama usaha)"}
              </h2>
              <span className={`status-badge status-${selectedItem.operational_status.toLowerCase()}`}>
                {STATUS_LABELS[selectedItem.operational_status]}
              </span>
            </div>
            <button
              type="button"
              className="button-secondary min-h-9 min-w-9 px-2.5 py-1 text-lg leading-none"
              aria-label="Tutup detail ringkas"
              onClick={() => setSelectedItem(null)}
            >
              ×
            </button>
          </div>
          <dl className="m-0 grid grid-cols-1 gap-3 px-5 py-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-muted">Pengusaha</dt>
              <dd className="m-0 font-semibold text-ink">{selectedItem.owner_name ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted">Jenis usaha</dt>
              <dd className="m-0 font-semibold text-ink">{selectedItem.business_type_raw ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted">Wilayah</dt>
              <dd className="m-0 font-semibold text-ink">
                {selectedItem.village_name}, {selectedItem.district_name}
              </dd>
            </div>
            <div>
              <dt className="text-muted">Asal data</dt>
              <dd className="m-0 font-semibold text-ink">
                {selectedItem.data_origin_label}
                {selectedItem.import_incomplete ? " · data impor belum lengkap" : ""}
              </dd>
            </div>
            <div>
              <dt className="text-muted">Revisi</dt>
              <dd className="m-0 font-semibold text-ink">Revisi {selectedItem.revision}</dd>
            </div>
            <div>
              <dt className="text-muted">Verifikasi terakhir</dt>
              <dd className="m-0 font-semibold text-ink">{formatWib(selectedItem.last_verified_at)}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-muted">Skala modal / penjualan</dt>
              <dd className="m-0 mt-0.5 text-ink">
                <ScaleSummary scale={selectedItem.scale} compact />
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-muted">Standardisasi</dt>
              <dd className="m-0 mt-1">
                <SimulasiLabel />
              </dd>
            </div>
          </dl>
          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line-soft bg-canvas px-5 py-3.5">
            <Link className="button no-underline" to={`/umkm/${selectedItem.id}`}>
              Buka halaman detail
            </Link>
            <button type="button" className="button-secondary" onClick={() => setSelectedItem(null)}>
              Tutup
            </button>
          </div>
        </ModalDialog>
      ) : null}
    </section>
  );
}
