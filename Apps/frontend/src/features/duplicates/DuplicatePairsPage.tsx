// Antrean pasangan duplikat untuk staf dinas (T075; contracts 002 §3.3 GET /api/duplicate-pairs).
// Filter kecamatan, desa, status penandaan, dan sumber. Tidak ada tombol gabung atau hapus usaha.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { matchReasonsText, parsePairPage, SOURCE_LABELS, STAFF_STATUS_LABELS, STAFF_STATUSES } from "./duplicateFormat";
import type { BusinessSummary, DuplicatePairPage, PairSource, StaffStatus } from "./types";

interface RegionItem {
  code: string;
  name: string;
}

const PAGE_SIZE = 20;

type LoadState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: DuplicatePairPage };

export function businessLabel(business: BusinessSummary): string {
  return [business.owner_name, business.business_name].filter(Boolean).join(" · ") || "(tanpa nama)";
}

export function DuplicatePairsPage() {
  const { onUnauthenticated } = useAuth();
  const [page, setPage] = useState(1);
  const [districtCode, setDistrictCode] = useState("");
  const [villageCode, setVillageCode] = useState("");
  const [staffStatus, setStaffStatus] = useState<StaffStatus | "">("BELUM_DITINJAU");
  const [source, setSource] = useState<PairSource | "">("");
  const [districts, setDistricts] = useState<RegionItem[]>([]);
  const [villages, setVillages] = useState<RegionItem[]>([]);
  const [load, setLoad] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    apiRequest<{ items: RegionItem[] }>("/api/reference/districts")
      .then((res) => setDistricts(res.items))
      .catch(() => setDistricts([]));
  }, []);

  useEffect(() => {
    if (!districtCode) {
      setVillages([]);
      return;
    }
    apiRequest<{ items: RegionItem[] }>(`/api/reference/villages?district_code=${encodeURIComponent(districtCode)}`)
      .then((res) => setVillages(res.items))
      .catch(() => setVillages([]));
  }, [districtCode]);

  const fetchList = useCallback(() => {
    setLoad({ status: "loading" });
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
    if (districtCode) params.set("district_code", districtCode);
    if (villageCode) params.set("village_code", villageCode);
    if (staffStatus) params.set("staff_status", staffStatus);
    if (source) params.set("source", source);
    apiRequest<unknown>(`/api/duplicate-pairs?${params.toString()}`)
      .then((data) => setLoad({ status: "ready", data: parsePairPage(data) }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({
          status: "error",
          message: error instanceof Error ? error.message : "Gagal memuat antrean duplikat.",
        });
      });
  }, [page, districtCode, villageCode, staffStatus, source, onUnauthenticated]);

  useEffect(fetchList, [fetchList]);

  const totalPages = load.status === "ready" ? Math.max(1, Math.ceil(load.data.total / PAGE_SIZE)) : 1;

  return (
    <section className="mx-auto max-w-[1120px]">
      <PageHeader
        title="Pasangan duplikat"
        description="Pasangan usaha yang mungkin sama. Penandaan staf hanya mencatat penilaian; usaha tidak digabung atau dihapus."
      />
      <Card padding="compact" className="toolbar mb-4 grid grid-cols-1 gap-3 md:grid-cols-4 md:items-end">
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
        <label className="toolbar-item">
          <span>Status penandaan</span>
          <select
            value={staffStatus}
            onChange={(e) => {
              setPage(1);
              setStaffStatus(e.target.value as StaffStatus | "");
            }}
          >
            <option value="">Semua status</option>
            {STAFF_STATUSES.map((s) => (
              <option key={s} value={s}>
                {STAFF_STATUS_LABELS[s]}
              </option>
            ))}
          </select>
        </label>
        <label className="toolbar-item">
          <span>Sumber</span>
          <select
            value={source}
            onChange={(e) => {
              setPage(1);
              setSource(e.target.value as PairSource | "");
            }}
          >
            <option value="">Semua sumber</option>
            {(Object.keys(SOURCE_LABELS) as PairSource[]).map((s) => (
              <option key={s} value={s}>
                {SOURCE_LABELS[s]}
              </option>
            ))}
          </select>
        </label>
      </Card>

      {load.status === "loading" ? <StateView state="loading" message="Memuat antrean duplikat…" /> : null}
      {load.status === "error" ? <StateView state="error" message={load.message} onRetry={fetchList} /> : null}
      {load.status === "ready" && load.data.items.length === 0 ? (
        <StateView state="empty" message="Tidak ada pasangan duplikat untuk filter ini." />
      ) : null}
      {load.status === "ready" && load.data.items.length > 0 ? (
        <>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Antrean pasangan duplikat, halaman {page}</caption>
              <thead>
                <tr>
                  <th scope="col">Usaha</th>
                  <th scope="col">Kandidat</th>
                  <th scope="col">Alasan cocok</th>
                  <th scope="col">Wilayah</th>
                  <th scope="col">Sumber</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {load.data.items.map((pair) => (
                  <tr key={pair.id}>
                    <td data-label="Usaha" className="cell-primary">
                      <Link to={`/duplikat/${pair.id}`}>{businessLabel(pair.business)}</Link>
                      <span className="cell-sub">{formatWib(pair.created_at)}</span>
                    </td>
                    <td data-label="Kandidat">{businessLabel(pair.candidate)}</td>
                    <td data-label="Alasan cocok">{matchReasonsText(pair.match_reasons)}</td>
                    <td data-label="Wilayah">
                      <span>
                        {pair.village.name ?? pair.village.code}
                        <span className="cell-sub">{pair.village.district_name ?? pair.village.district_code}</span>
                      </span>
                    </td>
                    <td data-label="Sumber">{SOURCE_LABELS[pair.source]}</td>
                    <td data-label="Status">{pair.staff_status_label}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <nav className="pagination card" aria-label="Halaman antrean duplikat">
            <button type="button" className="button-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Sebelumnya
            </button>
            <span>
              Halaman {page} dari {totalPages} ({load.data.total} pasangan)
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
