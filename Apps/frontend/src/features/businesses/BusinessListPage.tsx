// Daftar UMKM sesuai hak akses (FR-007, US1): pencarian nama, filter status, 20 per halaman,
// tampilan kosong/memuat/gagal/berhasil, label simulasi di setiap baris, kartu pada ponsel.
// Kata kunci pencarian tidak ditaruh di URL halaman (dapat berisi nama/NIK).
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { PageHeader } from "../../components/PageHeader";
import { ScaleSummary } from "../../components/ScaleSummary";
import { SimulasiLabel } from "../../components/SimulasiLabel";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { STATUS_LABELS, type BusinessList, type OperationalStatus } from "./types";

interface RegionItem {
  code: string;
  name: string;
}

const PAGE_SIZE = 20;
const SEARCH_DEBOUNCE_MS = 300;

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
  const hasReadyRef = useRef(false);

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

  // Pencarian otomatis (live search) setelah jeda singkat mengetik tanpa wajib tekan Enter.
  useEffect(() => {
    if (query === search) return;
    const timer = window.setTimeout(() => {
      setPage(1);
      setSearch(query);
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [query, search]);

  const fetchList = useCallback(() => {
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
        hasReadyRef.current = true;
        setLoad({ status: "ready", data });
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        hasReadyRef.current = false;
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat data." });
      })
      .finally(() => setRefreshing(false));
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

  const hasFilters = Boolean(query.trim() || status || districtCode || villageCode);
  const totalPages = load.status === "ready" ? Math.max(1, Math.ceil(load.data.total / PAGE_SIZE)) : 1;

  return (
    <section className="page">
      <PageHeader
        title="Daftar usaha"
        description="Usaha yang dapat Anda akses sesuai peran dan desa penugasan."
        actions={
          isOperator ? (
            <>
              <Link className="button-secondary" to="/draf">
                Draf tersimpan
              </Link>
              <Link className="button" to="/umkm/baru">
                <span aria-hidden="true">+</span> Tambah usaha
              </Link>
            </>
          ) : null
        }
      />

      <form className="toolbar card" onSubmit={handleSearch} role="search">
        <label className="toolbar-item toolbar-search">
          <span>Cari nama pengusaha atau nama usaha</span>
          <input
            type="search"
            placeholder="Ketik nama pengusaha atau nama usaha…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            maxLength={150}
          />
        </label>
        <label className="toolbar-item">
          <span>Status operasional</span>
          <select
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
            <table className="data-table">
              <caption className="visually-hidden">Daftar usaha, halaman {page}</caption>
              <thead>
                <tr>
                  <th scope="col">Nama usaha</th>
                  <th scope="col">Pengusaha</th>
                  <th scope="col">Jenis usaha</th>
                  <th scope="col">Desa</th>
                  <th scope="col">Status</th>
                  <th scope="col">Skala modal / penjualan</th>
                  <th scope="col">Revisi</th>
                  <th scope="col">Verifikasi terakhir</th>
                  <th scope="col">Standardisasi</th>
                </tr>
              </thead>
              <tbody>
                {load.data.items.map((item) => (
                  <tr key={item.id}>
                    <td data-label="Nama usaha" className="cell-primary">
                      <Link to={`/umkm/${item.id}`}>{item.business_name ?? "(tanpa nama usaha)"}</Link>
                      {item.data_origin === "IMPOR" ? (
                        <span className="cell-sub">
                          {item.data_origin_label}
                          {item.import_incomplete ? " · data impor belum lengkap" : ""}
                        </span>
                      ) : null}
                    </td>
                    <td data-label="Pengusaha">{item.owner_name ?? "—"}</td>
                    <td data-label="Jenis usaha">{item.business_type_raw ?? "—"}</td>
                    <td data-label="Desa">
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
                    <td data-label="Revisi">{item.revision}</td>
                    <td data-label="Verifikasi terakhir">{formatWib(item.last_verified_at)}</td>
                    <td data-label="Standardisasi">
                      <SimulasiLabel />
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
    </section>
  );
}
