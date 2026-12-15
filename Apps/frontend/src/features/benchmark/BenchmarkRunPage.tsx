// Halaman detail run benchmark read-only (fitur 003 T117; FR-042, FR-044, R16, R19).
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router";
import { Card } from "../../components/Card";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import {
  fetchBenchmarkCalls,
  fetchBenchmarkRecords,
  fetchBenchmarkRun,
  runExportDownloadUrl,
  runManifestDownloadUrl,
} from "./api";
import {
  EXCLUSION_LABELS,
  RUN_STATUS_LABELS,
  formatMetric,
  formatTokenSummary,
  selectionRuleText,
  shortSha,
  simulationBannerText,
} from "./benchmarkFormat";
import type { BenchmarkRecordItem, BenchmarkRunDetail, ModelCallItem } from "./types";

type LoadState<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

const PAGE_SIZE = 20;

export function BenchmarkRunPage() {
  const { id } = useParams<{ id: string }>();
  const { onUnauthenticated } = useAuth();
  const [runState, setRunState] = useState<LoadState<BenchmarkRunDetail>>({ status: "loading" });
  const [configFilter, setConfigFilter] = useState<string>("");
  const [recPage, setRecPage] = useState(1);
  const [recordsState, setRecordsState] = useState<
    LoadState<{ items: BenchmarkRecordItem[]; page: number; page_size: number; total: number }>
  >({ status: "loading" });
  const [callPage, setCallPage] = useState(1);
  const [callsState, setCallsState] = useState<
    LoadState<{ items: ModelCallItem[]; page: number; page_size: number; total: number }>
  >({ status: "loading" });

  const loadRun = useCallback(
    (silent = false) => {
      if (!id) return;
      if (!silent) setRunState({ status: "loading" });
      const controller = new AbortController();
      fetchBenchmarkRun(id, controller.signal)
        .then((data) => setRunState({ status: "ready", data }))
        .catch((error: unknown) => {
          if (controller.signal.aborted) return;
          if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
            onUnauthenticated();
            return;
          }
          if (!silent) {
            setRunState({
              status: "error",
              message: error instanceof ApiError ? error.message : "Gagal memuat detail run.",
            });
          }
        });
      return () => controller.abort();
    },
    [id, onUnauthenticated],
  );

  const loadRecords = useCallback(() => {
    if (!id) return;
    setRecordsState({ status: "loading" });
    const controller = new AbortController();
    fetchBenchmarkRecords(
      id,
      { configKey: configFilter || undefined, page: recPage, pageSize: PAGE_SIZE },
      controller.signal,
    )
      .then((data) => setRecordsState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
          onUnauthenticated();
          return;
        }
        setRecordsState({
          status: "error",
          message: error instanceof ApiError ? error.message : "Gagal memuat hasil per record.",
        });
      });
    return () => controller.abort();
  }, [id, configFilter, recPage, onUnauthenticated]);

  const loadCalls = useCallback(() => {
    if (!id) return;
    setCallsState({ status: "loading" });
    const controller = new AbortController();
    fetchBenchmarkCalls(id, { page: callPage, pageSize: PAGE_SIZE }, controller.signal)
      .then((data) => setCallsState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
          onUnauthenticated();
          return;
        }
        setCallsState({
          status: "error",
          message: error instanceof ApiError ? error.message : "Gagal memuat log pemanggilan.",
        });
      });
    return () => controller.abort();
  }, [id, callPage, onUnauthenticated]);

  useEffect(() => loadRun(false), [loadRun]);
  useEffect(() => loadRecords(), [loadRecords]);
  useEffect(() => loadCalls(), [loadCalls]);

  const isRunning =
    runState.status === "ready" &&
    (runState.data.status === "ANTRE" || runState.data.status === "BERJALAN");

  useEffect(() => {
    if (!isRunning) return;
    const timer = window.setInterval(() => {
      loadRun(true);
      loadRecords();
      loadCalls();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [isRunning, loadRun, loadRecords, loadCalls]);

  if (runState.status === "loading") {
    return (
      <section className="mx-auto max-w-[1120px]">
        <PageHeader title="Detail Run Benchmark" back={{ to: "/benchmark", label: "Kembali ke Benchmark" }} />
        <StateView state="loading" message="Memuat detail run…" />
      </section>
    );
  }
  if (runState.status === "error") {
    return (
      <section className="mx-auto max-w-[1120px]">
        <PageHeader title="Detail Run Benchmark" back={{ to: "/benchmark", label: "Kembali ke Benchmark" }} />
        <StateView state="error" message={runState.message} onRetry={() => loadRun(false)} />
      </section>
    );
  }

  const run = runState.data;
  const simBanner = simulationBannerText(run.is_simulated, run.simulation_label);
  const totalRecPages =
    recordsState.status === "ready" ? Math.max(1, Math.ceil(recordsState.data.total / PAGE_SIZE)) : 1;
  const totalCallPages =
    callsState.status === "ready" ? Math.max(1, Math.ceil(callsState.data.total / PAGE_SIZE)) : 1;

  return (
    <section className="mx-auto max-w-[1120px]">
      <PageHeader
        title={`Run Benchmark · ${RUN_STATUS_LABELS[run.status]}`}
        back={{ to: "/benchmark", label: "Kembali ke Benchmark" }}
        description={
          <>
            {simBanner ? <p className="simulasi-label">{simBanner}</p> : null}
            <p>
              Manifest: <code>{run.manifest.filename}</code> ({run.manifest.dataset_label}) · SHA
              konfigurasi: <code title={run.config_sha256}>{shortSha(run.config_sha256)}</code> ·
              Kemajuan: <strong>{run.progress.done} / {run.progress.total}</strong>
            </p>
            <p>
              Dibuat oleh {run.created_by.display_name} pada {formatWib(run.created_at)}
              {run.finished_at ? ` · Selesai ${formatWib(run.finished_at)}` : ""}
            </p>
          </>
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <a className="button-secondary" href={runManifestDownloadUrl(run.id)} download>
              Unduh manifest run
            </a>
            <a className="button-secondary" href={runExportDownloadUrl(run.id)} download>
              Unduh ekspor JSON
            </a>
          </div>
        }
      />

      {run.status === "DITOLAK" && run.rejection_reasons.length > 0 ? (
        <section className="state-view state-error benchmark-alert" role="alert">
          <h2>Run Ditolak Pemeriksaan Awal</h2>
          <ul>
            {run.rejection_reasons.map((r) => (
              <li key={r.code}>
                <strong>{r.code}</strong>: {r.message}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {run.status === "GAGAL" && run.error_summary ? (
        <section className="state-view state-error benchmark-alert" role="alert">
          <h2>Run Gagal</h2>
          <p>{run.error_summary}</p>
        </section>
      ) : null}

      {run.summary ? (
        <Card
          as="section"
          padding="compact"
          className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
          aria-labelledby="summary-heading"
        >
          <h2 id="summary-heading">Ringkasan Metrik Pengembangan</h2>
          <p>
            Himpunan evaluasi bersama: total <strong>{run.summary.evaluation_set.n_total}</strong>,
            efektif <strong>{run.summary.evaluation_set.n_effective}</strong> (eksklusi —
            informasi tidak memadai: {run.summary.evaluation_set.n_excluded.INFORMASI_TIDAK_MEMADAI ?? 0},
            contoh P2b: {run.summary.evaluation_set.n_excluded.CONTOH_P2B ?? 0},
            tanpa label: {run.summary.evaluation_set.n_excluded.TANPA_LABEL ?? 0}).
          </p>
          <p className="field-hint">{selectionRuleText(run.summary.selection_rule)}</p>

          <div className="benchmark-scroll-x">
            <table className="benchmark-table">
              <thead>
                <tr>
                  <th scope="col">Konfigurasi</th>
                  <th scope="col">Recall@k Gol. Pokok</th>
                  <th scope="col">Acc@1 Gol. Pokok</th>
                  <th scope="col">Acc@1 5 Digit</th>
                  <th scope="col">Gagal</th>
                  <th scope="col">Abstain</th>
                  <th scope="col">Halusinasi</th>
                  <th scope="col">Latensi (median / p95)</th>
                  <th scope="col">Token</th>
                  <th scope="col">Biaya</th>
                  <th scope="col">Aturan Seleksi</th>
                </tr>
              </thead>
              <tbody>
                {run.summary.configs.map((c) => {
                  const failText =
                    Object.keys(c.failures).length === 0
                      ? "—"
                      : Object.entries(c.failures)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(", ");
                  const hallText =
                    c.hallucination.value !== null
                      ? `${(c.hallucination.value * 100).toLocaleString("id-ID", { maximumFractionDigits: 1 })}% (n = ${c.hallucination.n})`
                      : `Belum tersedia (n = ${c.hallucination.n})`;
                  const latText =
                    c.latency_ms.median !== null
                      ? `${c.latency_ms.median} ms / ${c.latency_ms.p95 ?? "-"} ms`
                      : "—";
                  const tokText = formatTokenSummary(c.tokens);
                  const costText =
                    c.cost.value !== null ? String(c.cost.value) : c.cost.null_reason ?? "Tidak diketahui";
                  return (
                    <tr key={c.config_key}>
                      <td className="whitespace-nowrap">
                        <code>{c.config_key}</code>
                      </td>
                      <td className="whitespace-nowrap">{formatMetric(c.recall_at_k_major)}</td>
                      <td className="whitespace-nowrap">{formatMetric(c.acc1_major)}</td>
                      <td className="whitespace-nowrap">{formatMetric(c.acc1_class)}</td>
                      <td>{failText}</td>
                      <td>{c.abstain}</td>
                      <td className="whitespace-nowrap">{hallText}</td>
                      <td className="whitespace-nowrap">{latText}</td>
                      <td>{tokText}</td>
                      <td>{costText}</td>
                      <td className="whitespace-nowrap">{c.meets_selection_rule ? "Memenuhi (k terkecil)" : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {run.summary.configs.some((c) => c.tokens.null_reason !== null) ? (
            <p className="field-hint">
              Total token tidak dijumlahkan bila ada pemanggilan yang belum melaporkan token (mis.
              timeout); token per pemanggilan yang berhasil tetap tercatat di Log Pemanggilan Model.
            </p>
          ) : null}
        </Card>
      ) : null}

      <Card
        as="section"
        padding="compact"
        className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
        aria-labelledby="records-heading"
      >
        <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2 [&>h2]:mb-0">
          <h2 id="records-heading">Hasil per Record</h2>
          {run.summary ? (
            <label className="toolbar-item w-full min-w-0 max-w-full min-[720px]:w-auto min-[720px]:flex-row min-[720px]:items-center min-[720px]:gap-2 [&>span]:whitespace-nowrap print:hidden">
              <span>Filter konfigurasi</span>
              <select
                className="min-h-11 w-full max-w-full rounded-[var(--radius-control)] border border-line-input bg-surface px-2.5 py-2 font-[inherit] text-base font-normal text-ink min-[720px]:w-auto min-[720px]:min-w-[12rem]"
                value={configFilter}
                onChange={(e) => {
                  setConfigFilter(e.target.value);
                  setRecPage(1);
                }}
              >
                <option value="">Semua konfigurasi</option>
                {run.summary.configs.map((c) => (
                  <option key={c.config_key} value={c.config_key}>
                    {c.config_key}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>

        {recordsState.status === "loading" ? (
          <StateView state="loading" message="Memuat hasil per record…" />
        ) : null}
        {recordsState.status === "error" ? (
          <StateView state="error" message={recordsState.message} onRetry={loadRecords} />
        ) : null}
        {recordsState.status === "ready" && recordsState.data.items.length === 0 ? (
          <StateView state="empty" message="Belum ada hasil per record." />
        ) : null}
        {recordsState.status === "ready" && recordsState.data.items.length > 0 ? (
          <>
            <div className="benchmark-scroll-x benchmark-scroll-sticky">
              <table className="benchmark-table benchmark-table-records">
                <thead>
                  <tr>
                    <th scope="col">ID &amp; Konfig</th>
                    <th scope="col">Payload Tersamar</th>
                    <th scope="col">Kandidat</th>
                    <th scope="col">Keluaran Mentah (Terperiksa)</th>
                    <th scope="col">Pelanggaran</th>
                    <th scope="col">Prediksi</th>
                    <th scope="col">Label</th>
                    <th scope="col">Eksklusi</th>
                  </tr>
                </thead>
                <tbody>
                  {recordsState.data.items.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <code className="whitespace-nowrap">{r.record_id}</code>
                        <span className="cell-sub whitespace-nowrap">{r.config_key}</span>
                      </td>
                      <td>
                        {r.payload.jenis_usaha ?? "-"}
                        {r.payload.deskripsi_produk ? ` · ${r.payload.deskripsi_produk}` : ""}
                        <span className="cell-sub">{r.payload.kecamatan ?? "-"}</span>
                      </td>
                      <td>
                        {r.candidates.length === 0
                          ? r.retrieval_status
                          : r.candidates
                              .slice(0, 3)
                              .map((c) => `${c.rank}. ${c.code}`)
                              .join(", ")}
                      </td>
                      <td className="benchmark-raw-cell">{r.raw_output ?? "—"}</td>
                      <td>{r.violations.length === 0 ? "—" : r.violations.join(", ")}</td>
                      <td className="whitespace-nowrap">
                        {r.is_abstain
                          ? "ABSTAIN (PERLU_VERIFIKASI)"
                          : r.predicted_class
                            ? `${r.predicted_class} (GP ${r.predicted_major_group})`
                            : "—"}
                      </td>
                      <td className="whitespace-nowrap">
                        {r.label_class
                          ? `${r.label_class} (GP ${r.label_major_group})`
                          : r.label_major_group ?? "—"}
                      </td>
                      <td>{r.exclusion_reason ? (EXCLUSION_LABELS[r.exclusion_reason] ?? r.exclusion_reason) : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {totalRecPages > 1 ? (
              <nav className="pagination card" aria-label="Halaman hasil record">
                <button
                  type="button"
                  className="button-secondary"
                  disabled={recPage <= 1}
                  onClick={() => setRecPage(recPage - 1)}
                >
                  Sebelumnya
                </button>
                <span>
                  Halaman {recPage} dari {totalRecPages}
                </span>
                <button
                  type="button"
                  className="button-secondary"
                  disabled={recPage >= totalRecPages}
                  onClick={() => setRecPage(recPage + 1)}
                >
                  Berikutnya
                </button>
              </nav>
            ) : null}
          </>
        ) : null}
      </Card>

      <Card
        as="section"
        padding="compact"
        className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
        aria-labelledby="calls-heading"
      >
        <h2 id="calls-heading">Log Pemanggilan Model</h2>
        {callsState.status === "loading" ? (
          <StateView state="loading" message="Memuat log pemanggilan…" />
        ) : null}
        {callsState.status === "error" ? (
          <StateView state="error" message={callsState.message} onRetry={loadCalls} />
        ) : null}
        {callsState.status === "ready" && callsState.data.items.length === 0 ? (
          <StateView state="empty" message="Belum ada pemanggilan tercatat." />
        ) : null}
        {callsState.status === "ready" && callsState.data.items.length > 0 ? (
          <>
            <div className="benchmark-scroll-x benchmark-scroll-sticky">
              <table className="benchmark-table benchmark-table-records">
                <thead>
                  <tr>
                    <th scope="col">Record &amp; Konfig</th>
                    <th scope="col">Jenis</th>
                    <th scope="col">Adapter</th>
                    <th scope="col">Status</th>
                    <th scope="col">Durasi</th>
                    <th scope="col">Token</th>
                    <th scope="col">Biaya</th>
                  </tr>
                </thead>
                <tbody>
                  {callsState.data.items.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <code className="whitespace-nowrap">{c.record_id ?? "—"}</code>
                        <span className="cell-sub whitespace-nowrap">{c.config_key ?? "—"}</span>
                      </td>
                      <td>
                        {c.call_kind} (ke-{c.attempt}
                        {c.sample_index !== null ? `, sampel ${c.sample_index}` : ""})
                      </td>
                      <td>
                        {c.adapter_kind} · {c.adapter_name}
                      </td>
                      <td>{c.status}</td>
                      <td className="whitespace-nowrap">{c.duration_ms} ms</td>
                      <td>
                        {c.tokens_in !== null && c.tokens_out !== null
                          ? `${c.tokens_in} / ${c.tokens_out}`
                          : c.token_null_reason ?? "—"}
                      </td>
                      <td>{c.cost !== null ? `${c.cost} ${c.cost_currency ?? ""}` : c.cost_null_reason ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {totalCallPages > 1 ? (
              <nav className="pagination card" aria-label="Halaman log pemanggilan">
                <button
                  type="button"
                  className="button-secondary"
                  disabled={callPage <= 1}
                  onClick={() => setCallPage(callPage - 1)}
                >
                  Sebelumnya
                </button>
                <span>
                  Halaman {callPage} dari {totalCallPages}
                </span>
                <button
                  type="button"
                  className="button-secondary"
                  disabled={callPage >= totalCallPages}
                  onClick={() => setCallPage(callPage + 1)}
                >
                  Berikutnya
                </button>
              </nav>
            ) : null}
          </>
        ) : null}
      </Card>
    </section>
  );
}
