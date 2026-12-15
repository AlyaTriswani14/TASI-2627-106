// Detail batch impor: pengaturan, pratinjau, koreksi, dan konfirmasi (T049; contracts 002 §3.1).
// Ringkasan per status dan baris kosong dilewati, filter status, halaman 50 baris. Setiap baris
// menampilkan nomor baris sumber, atribut, nilai sumber, dan pesan temuan dari server.
// Fase 4 (T059, T064): batalkan impor (dua langkah), unduh berkas sumber, peringatan impor ulang,
// dan daftar kejadian audit batch (tindakan, pelaku, waktu, hitungan).
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { duplicateMatchText } from "../duplicates/duplicateFormat";
import { CommitDialog } from "./CommitDialog";
import { ImportSetupStep } from "./ImportSetupStep";
import {
  attributeLabel,
  BATCH_STATUS_LABELS,
  eventCountsText,
  formatFileSize,
  parseRowPage,
  ROW_STATUS_LABELS,
  ROW_STATUSES,
  mappingChangeNotices,
  REIMPORT_REASON_LABELS,
  sourceValue,
  capitalResultText,
  summaryItems,
  type ReimportReason,
} from "./importFormat";
import { RowCorrectionDialog } from "./RowCorrectionDialog";
import type { ImportBatchDetail, ImportRow, Mapping, PreviousBatch, RowPage, RowStatus } from "./types";

const PAGE_SIZE = 50;

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; batch: ImportBatchDetail };

export function ImportPreviewPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { onUnauthenticated } = useAuth();
  const { showToast } = useToast();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [notices, setNotices] = useState<string[]>([]);
  const [rows, setRows] = useState<RowPage | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const [filter, setFilter] = useState<RowStatus | "">("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<ImportRow | null>(null);
  const [committing, setCommitting] = useState(false);
  const [showSetup, setShowSetup] = useState(false);
  const [reimportFromCommit, setReimportFromCommit] = useState<PreviousBatch | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [cancelling, setCancelling] = useState(false);

  const handleError = useCallback(
    (error: unknown, fallback: string) => {
      if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
        onUnauthenticated();
        return null;
      }
      return error instanceof ApiError ? error.message : fallback;
    },
    [onUnauthenticated],
  );

  const fetchBatch = useCallback(() => {
    apiRequest<ImportBatchDetail>(`/api/imports/${id}`)
      .then((batch) => setLoad({ status: "ready", batch }))
      .catch((error: unknown) => {
        const message = handleError(error, "Gagal memuat impor.");
        if (message) setLoad({ status: "error", message });
      });
  }, [id, handleError]);

  const fetchRows = useCallback(() => {
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
    if (filter) params.append("status", filter);
    apiRequest<unknown>(`/api/imports/${id}/rows?${params}`)
      .then((data) => {
        setRows(parseRowPage(data));
        setRowError(null);
      })
      .catch((error: unknown) => {
        const message = handleError(error, "Gagal memuat baris pratinjau.");
        if (message) setRowError(message);
      });
  }, [id, page, filter, handleError]);

  useEffect(fetchBatch, [fetchBatch]);

  const batchStatus = load.status === "ready" ? load.batch.status : null;
  useEffect(() => {
    if (batchStatus === "PRATINJAU" || batchStatus === "DIKONFIRMASI") fetchRows();
  }, [batchStatus, fetchRows]);

  const cancelImport = useCallback(async () => {
    setCancelling(true);
    try {
      await apiRequest<void>(`/api/imports/${id}`, { method: "DELETE" });
      showToast("Impor dibatalkan. Berkas dan baris pratinjau dihapus.", "success");
      navigate("/impor");
    } catch (error) {
      const message = handleError(error, "Pembatalan gagal.");
      if (message) showToast(message, "error");
      setConfirmCancel(false);
      fetchBatch();
    } finally {
      setCancelling(false);
    }
  }, [id, navigate, showToast, handleError, fetchBatch]);

  const back = { to: "/impor", label: "Kembali ke daftar impor" };
  if (load.status === "loading") return <StateView state="loading" message="Memuat impor…" />;
  if (load.status === "error") {
    return (
      <section className="mx-auto max-w-[1120px]">
        <PageHeader title="Impor data" back={back} />
        <StateView state="error" message={load.message} onRetry={fetchBatch} />
      </section>
    );
  }

  const batch = load.batch;
  const mapping: Mapping = batch.mapping ?? {};
  const editable = batch.status === "PRATINJAU";
  const totalPages = rows ? Math.max(1, Math.ceil(rows.total / PAGE_SIZE)) : 1;

  return (
    <section className="mx-auto max-w-[1120px]">
      <PageHeader
        title={batch.file_name ?? "Impor data"}
        back={back}
        description={
          <p>
            {BATCH_STATUS_LABELS[batch.status]} · {formatFileSize(batch.file_size)} · diunggah{" "}
            {formatWib(batch.uploaded_at)} oleh {batch.uploaded_by.display_name}
            {batch.capital_rule_version ? ` · aturan modal ${batch.capital_rule_version}` : ""}
          </p>
        }
        actions={
          <>
            {batch.status !== "DIBATALKAN" ? (
              <a className="button button-secondary" href={`/api/imports/${batch.id}/source-file`} download>
                Unduh berkas sumber
              </a>
            ) : null}
            {editable ? (
              <>
                <button type="button" className="button-secondary" onClick={() => setShowSetup(!showSetup)}>
                  {showSetup ? "Tutup pengaturan" : "Ubah sheet atau pemetaan"}
                </button>
                <button type="button" onClick={() => setCommitting(true)} disabled={committing}>
                  Konfirmasi impor
                </button>
              </>
            ) : null}
            {batch.status === "UNGGAHAN" || editable ? (
              <button
                type="button"
                className="button-danger"
                onClick={() => setConfirmCancel(true)}
                disabled={confirmCancel || cancelling}
              >
                Batalkan impor
              </button>
            ) : null}
          </>
        }
      />

      {confirmCancel ? (
        <div className="alert alert-error" role="alertdialog" aria-labelledby="judul-batal-impor">
          <p id="judul-batal-impor">
            Batalkan impor ini? Berkas sumber dan seluruh baris pratinjau beserta koreksinya akan dihapus. Tindakan ini
            tidak dapat dibatalkan.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className="button-danger" onClick={cancelImport} disabled={cancelling}>
              {cancelling ? "Membatalkan…" : "Ya, batalkan impor"}
            </button>
            <button type="button" className="button-secondary" onClick={() => setConfirmCancel(false)} disabled={cancelling}>
              Tidak
            </button>
          </div>
        </div>
      ) : null}

      {batch.status === "DIBATALKAN" ? (
        <p className="alert alert-warning">Impor ini sudah dibatalkan; berkas sumber dan baris pratinjau telah dihapus.</p>
      ) : null}

      {batch.previous_batch && batch.reimport_reason ? (
        <p className="notice-warning">
          Impor ulang atas batch {formatWib(batch.previous_batch.committed_at)} dilanjutkan dengan alasan:{" "}
          {REIMPORT_REASON_LABELS[batch.reimport_reason as ReimportReason] ?? batch.reimport_reason}.
        </p>
      ) : null}

      {batch.status === "UNGGAHAN" || (editable && (showSetup || reimportFromCommit)) ? (
        <ImportSetupStep
          key={reimportFromCommit?.id ?? "pengaturan"}
          batch={batch}
          initialReimport={reimportFromCommit}
          onUnauthenticated={onUnauthenticated}
          onCancelBatch={() => setConfirmCancel(true)}
          onBuilt={(preview) => {
            setReimportFromCommit(null);
            const { stale_corrections, cancelled_corrections, ...rest } = preview;
            const changed = mappingChangeNotices({ stale_corrections, cancelled_corrections });
            setNotices(changed);
            setLoad({ status: "ready", batch: { ...batch, ...rest } });
            setShowSetup(false);
            setPage(1);
            fetchRows();
            fetchBatch(); // kejadian batch (mis. impor ulang dilanjutkan) ikut diperbarui
            if (changed.length > 0) showToast(changed.join(" "), "warning");
          }}
        />
      ) : null}

      {batch.status === "DIKONFIRMASI" ? (
        <p className="alert alert-success">
          Impor dikonfirmasi {formatWib(batch.committed_at)}
          {batch.committed_by ? ` oleh ${batch.committed_by.display_name}` : ""}; {batch.created_count} usaha baru
          tercipta.
        </p>
      ) : null}

      {batch.status === "PRATINJAU" || batch.status === "DIKONFIRMASI" ? (
        <>
          <dl
            className="card mt-0 mb-4 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-3 px-5 py-4 [&_dt]:text-sm [&_dt]:text-muted [&_dd]:m-0 [&_dd]:text-2xl [&_dd]:font-bold"
            aria-label="Ringkasan pratinjau"
          >
            {summaryItems(batch.summary).map((item) => (
              <div key={item.key}>
                <dt>{item.label}</dt>
                <dd>{item.count}</dd>
              </div>
            ))}
          </dl>
          {notices.map((notice) => (
            <p key={notice} className="notice-warning" role="status">
              {notice}
            </p>
          ))}

          <div className="toolbar card">
            <label className="toolbar-item">
              <span>Status baris</span>
              <select
                value={filter}
                onChange={(e) => {
                  setPage(1);
                  setFilter(e.target.value as RowStatus | "");
                }}
              >
                <option value="">Semua status</option>
                {ROW_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {ROW_STATUS_LABELS[status]}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {rowError ? <StateView state="error" message={rowError} onRetry={fetchRows} /> : null}
          {rows && rows.items.length === 0 ? <StateView state="empty" message="Tidak ada baris dengan status ini." /> : null}
          {rows && rows.items.length > 0 ? (
            <>
              <div className="table-wrap table-wrap-sticky">
                <table className="data-table">
                  <caption className="visually-hidden">Baris pratinjau, halaman {page}</caption>
                  <thead>
                    <tr>
                      <th scope="col">Baris</th>
                      <th scope="col">Status</th>
                      <th scope="col">Nama pengusaha</th>
                      <th scope="col">Desa / Kecamatan (sumber)</th>
                      <th scope="col">Modal (sumber)</th>
                      <th scope="col">Temuan</th>
                      {editable ? <th scope="col">Tindakan</th> : null}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.items.map((row) => (
                      <tr key={row.row_number}>
                        <td data-label="Baris" className="cell-primary">
                          {row.row_number}
                        </td>
                        <td data-label="Status">
                          <span className={`row-status row-status-${row.status.toLowerCase()}`}>
                            {ROW_STATUS_LABELS[row.status]}
                          </span>
                        </td>
                        <td data-label="Nama pengusaha">{sourceValue(row, mapping, "owner_name")}</td>
                        <td data-label="Desa / Kecamatan (sumber)">
                          <span>
                            {sourceValue(row, mapping, "village")}
                            <span className="cell-sub">{sourceValue(row, mapping, "district")}</span>
                          </span>
                        </td>
                        <td data-label="Modal (sumber)">
                          <span>
                            {sourceValue(row, mapping, "capital")}
                            {capitalResultText(row) ? <span className="cell-sub">{capitalResultText(row)}</span> : null}
                          </span>
                        </td>
                        <td data-label="Temuan">
                          {row.findings.length === 0 ? (
                            "—"
                          ) : (
                            <ul className="finding-list">
                              {row.findings.map((f) => (
                                <li key={`${f.field}-${f.code}`} className={`finding finding-${f.severity.toLowerCase()}`}>
                                  <strong>{attributeLabel(f.field)}:</strong> {f.message}
                                </li>
                              ))}
                            </ul>
                          )}
                          {row.duplicate_matches.length > 0 ? (
                            <span className="cell-sub">
                              Kandidat duplikat: {row.duplicate_matches.map(duplicateMatchText).join("; ")}
                            </span>
                          ) : null}
                          {row.corrections.some((c) => c.cancelled) ? (
                            <span className="cell-sub">Ada koreksi yang dibatalkan karena pemetaan dipindah</span>
                          ) : null}
                          {row.corrections.some((c) => c.stale && !c.cancelled) ? (
                            <span className="cell-sub">Ada koreksi usang</span>
                          ) : null}
                        </td>
                        {editable ? (
                          <td data-label="Tindakan">
                            <button type="button" className="button-secondary" onClick={() => setEditing(row)}>
                              Koreksi
                            </button>
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <nav className="pagination card" aria-label="Halaman baris">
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
        </>
      ) : null}

      {editing ? (
        <RowCorrectionDialog
          batchId={batch.id}
          row={editing}
          mapping={mapping}
          onUnauthenticated={onUnauthenticated}
          onClose={() => setEditing(null)}
          onApplied={(result) => {
            setLoad({ status: "ready", batch: { ...batch, summary: result.summary } });
            setEditing(null);
            fetchRows();
            showToast(
              result.rows.length > 1 ? `${result.rows.length} baris dikoreksi.` : `Baris ${result.rows[0]?.row_number} dikoreksi.`,
              "success",
            );
          }}
        />
      ) : null}

      {load.batch.events.length > 0 ? (
        <section className="card detail-section" aria-labelledby="judul-kejadian-batch">
          <h2 id="judul-kejadian-batch">Riwayat batch</h2>
          <ol className="event-list m-0 grid list-disc gap-1.5 px-5 py-3.5 pl-8">
            {load.batch.events.map((event, index) => (
              <li key={`${event.action}-${index}`}>
                <strong>{event.action_label}</strong> · {event.actor.display_name} · {formatWib(event.occurred_at)}
                {event.reason_label ? ` · alasan: ${event.reason_label}` : ""}
                {eventCountsText(event.counts) ? ` · ${eventCountsText(event.counts)}` : ""}
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {committing ? (
        <CommitDialog
          batchId={batch.id}
          summary={batch.summary}
          onUnauthenticated={onUnauthenticated}
          onClose={() => setCommitting(false)}
          onReimportRequired={(previous) => {
            setCommitting(false);
            setReimportFromCommit(previous);
          }}
          onCommitted={(committed) => {
            setCommitting(false);
            setLoad({ status: "ready", batch: { ...batch, ...committed } });
            fetchBatch();
            showToast(`Impor dikonfirmasi: ${committed.created_count} usaha baru.`, "success");
          }}
        />
      ) : null}
    </section>
  );
}
