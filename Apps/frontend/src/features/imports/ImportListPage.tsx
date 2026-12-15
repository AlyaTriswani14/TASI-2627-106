// Daftar batch impor terbaru (T047; contracts 002 §3.1 GET /api/imports). Hanya untuk staf dinas.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { BATCH_STATUS_LABELS, formatFileSize } from "./importFormat";
import type { BatchPage } from "./types";

const PAGE_SIZE = 20;

type LoadState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: BatchPage };

export function ImportListPage() {
  const { onUnauthenticated } = useAuth();
  const [page, setPage] = useState(1);
  const [load, setLoad] = useState<LoadState>({ status: "loading" });

  const fetchList = useCallback(() => {
    setLoad({ status: "loading" });
    apiRequest<BatchPage>(`/api/imports?page=${page}&page_size=${PAGE_SIZE}`)
      .then((data) => setLoad({ status: "ready", data }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat daftar impor." });
      });
  }, [page, onUnauthenticated]);

  useEffect(fetchList, [fetchList]);

  const totalPages = load.status === "ready" ? Math.max(1, Math.ceil(load.data.total / PAGE_SIZE)) : 1;

  return (
    <section className="mx-auto max-w-[1120px]">
      <PageHeader
        title="Impor data"
        description="Impor berkas Excel (.xlsx) berisi data UMKM. Gunakan hanya data sintetis pada prototipe ini."
        actions={
          <Link className="button" to="/impor/baru">
            Unggah berkas
          </Link>
        }
      />
      {load.status === "loading" ? <StateView state="loading" message="Memuat daftar impor…" /> : null}
      {load.status === "error" ? <StateView state="error" message={load.message} onRetry={fetchList} /> : null}
      {load.status === "ready" && load.data.items.length === 0 ? (
        <StateView state="empty" message="Belum ada impor." />
      ) : null}
      {load.status === "ready" && load.data.items.length > 0 ? (
        <>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Daftar impor, halaman {page}</caption>
              <thead>
                <tr>
                  <th scope="col">Berkas</th>
                  <th scope="col">Status</th>
                  <th scope="col">Diunggah</th>
                  <th scope="col">Bermasalah</th>
                  <th scope="col">Usaha tercipta</th>
                </tr>
              </thead>
              <tbody>
                {load.data.items.map((batch) => (
                  <tr key={batch.id}>
                    <td data-label="Berkas" className="cell-primary">
                      <Link to={`/impor/${batch.id}`}>{batch.file_name ?? "(berkas dihapus)"}</Link>
                      <span className="cell-sub">
                        {formatFileSize(batch.file_size)}
                        {batch.sheet_name ? ` · sheet ${batch.sheet_name}` : ""}
                      </span>
                    </td>
                    <td data-label="Status">
                      <span className={`import-status import-status-${batch.status.toLowerCase()}`}>
                        {BATCH_STATUS_LABELS[batch.status]}
                      </span>
                    </td>
                    <td data-label="Diunggah">
                      <span>
                        {formatWib(batch.uploaded_at)}
                        <span className="cell-sub">{batch.uploaded_by.display_name}</span>
                      </span>
                    </td>
                    <td data-label="Bermasalah">{batch.status === "UNGGAHAN" ? "—" : batch.summary.problem ?? 0}</td>
                    <td data-label="Usaha tercipta">{batch.created_count ?? "—"}</td>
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
