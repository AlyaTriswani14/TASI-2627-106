// Halaman utama Benchmark Pengembangan khusus staf dinas (fitur 003 T116; R19, FR-042).
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import {
  fetchAvailableManifests,
  fetchBenchmarkOptions,
  fetchBenchmarkRuns,
  fetchRegisteredManifests,
} from "./api";
import {
  ADAPTER_STATUS_LABELS,
  DINAS_RULE_LABELS,
  DINAS_STATUS_LABELS,
  RUN_STATUS_LABELS,
  simulationBannerText,
} from "./benchmarkFormat";
import { ManifestPanel } from "./ManifestPanel";
import { RunConfigForm } from "./RunConfigForm";
import type {
  AvailableManifestItem,
  BenchmarkOptions,
  BenchmarkRunListItem,
  DevManifest,
} from "./types";

const RUNS_PAGE_SIZE = 10;

type LoadState<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

interface PageData {
  options: BenchmarkOptions;
  available: AvailableManifestItem[];
  registered: DevManifest[];
}

export function BenchmarkPage() {
  const { onUnauthenticated } = useAuth();
  const [pageState, setPageState] = useState<LoadState<PageData>>({ status: "loading" });
  const [runsPage, setRunsPage] = useState(1);
  const [runsState, setRunsState] = useState<
    LoadState<{ items: BenchmarkRunListItem[]; page: number; page_size: number; total: number }>
  >({ status: "loading" });

  const loadBase = useCallback(() => {
    setPageState({ status: "loading" });
    const controller = new AbortController();
    Promise.all([
      fetchBenchmarkOptions(controller.signal),
      fetchAvailableManifests(controller.signal),
      fetchRegisteredManifests(controller.signal),
    ])
      .then(([options, avail, reg]) => {
        setPageState({
          status: "ready",
          data: { options, available: avail.items, registered: reg.items },
        });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
          onUnauthenticated();
          return;
        }
        setPageState({
          status: "error",
          message: error instanceof ApiError ? error.message : "Gagal memuat halaman benchmark.",
        });
      });
    return () => controller.abort();
  }, [onUnauthenticated]);

  const loadRuns = useCallback(
    (silent = false) => {
      if (!silent) setRunsState({ status: "loading" });
      const controller = new AbortController();
      fetchBenchmarkRuns(runsPage, RUNS_PAGE_SIZE, controller.signal)
        .then((data) => setRunsState({ status: "ready", data }))
        .catch((error: unknown) => {
          if (controller.signal.aborted) return;
          if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
            onUnauthenticated();
            return;
          }
          if (!silent) {
            setRunsState({
              status: "error",
              message: error instanceof ApiError ? error.message : "Gagal memuat daftar run.",
            });
          }
        });
      return () => controller.abort();
    },
    [runsPage, onUnauthenticated],
  );

  useEffect(loadBase, [loadBase]);
  useEffect(() => loadRuns(false), [loadRuns]);

  const hasActiveRun =
    runsState.status === "ready" &&
    runsState.data.items.some((r) => r.status === "ANTRE" || r.status === "BERJALAN");

  useEffect(() => {
    if (!hasActiveRun) return;
    const timer = window.setInterval(() => {
      loadRuns(true);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [hasActiveRun, loadRuns]);

  const refreshManifests = useCallback(() => {
    Promise.all([fetchAvailableManifests(), fetchRegisteredManifests()])
      .then(([avail, reg]) => {
        setPageState((prev) =>
          prev.status === "ready"
            ? { ...prev, data: { ...prev.data, available: avail.items, registered: reg.items } }
            : prev,
        );
      })
      .catch(() => {});
  }, []);

  const totalRunPages =
    runsState.status === "ready" ? Math.max(1, Math.ceil(runsState.data.total / RUNS_PAGE_SIZE)) : 1;

  return (
    <section className="mx-auto max-w-[1120px]">
      <PageHeader
        title="Benchmark Pengembangan"
        description="Uji retrieval dan standardisasi KBLI pada split pengembangan. Semua run simulasi/sintetis bukan hasil penelitian dan tidak menetapkan model pemenang."
      />

      {pageState.status === "loading" ? (
        <StateView state="loading" message="Memuat status lingkungan benchmark…" />
      ) : null}
      {pageState.status === "error" ? (
        <StateView state="error" message={pageState.message} onRetry={loadBase} />
      ) : null}

      {pageState.status === "ready" ? (
        <>
          <Card
            as="section"
            padding="compact"
            className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
            aria-labelledby="env-heading"
          >
            <h2 id="env-heading">Status Lingkungan</h2>
            <div className="grid grid-cols-1 gap-x-5 gap-y-3 min-[720px]:grid-cols-3">
              <div>
                <p className="font-semibold text-muted">Mode &amp; Vektor</p>
                <p>
                  Mode: <strong>{pageState.data.options.mode}</strong> · Backend vektor:{" "}
                  <strong>{pageState.data.options.vector_backend ?? "tidak diketahui"}</strong>
                </p>
                <p>
                  Kamus:{" "}
                  {pageState.data.options.kbli
                    ? `${pageState.data.options.kbli.version_label} (${pageState.data.options.kbli.pdf_match_status})`
                    : "Belum dimuat"}
                </p>
              </div>
              <div>
                <p className="font-semibold text-muted">Adapter Model</p>
                <ul className="mt-1 mb-0 list-disc pl-[1.125rem]">
                  {pageState.data.options.adapters.map((a) => (
                    <li key={a.kind}>
                      <span>{a.kind}</span>:{" "}
                      <strong>{ADAPTER_STATUS_LABELS[a.status] ?? a.status}</strong>
                      {a.name ? ` (${a.name})` : ""}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="font-semibold text-muted">Aturan Dinas (KBLI)</p>
                <ul className="mt-1 mb-0 list-disc pl-[1.125rem]">
                  {pageState.data.options.dinas_rules.map((r) => (
                    <li key={r.kind}>
                      <span>{DINAS_RULE_LABELS[r.kind] ?? r.kind}</span>:{" "}
                      <strong>{DINAS_STATUS_LABELS[r.status] ?? r.status}</strong>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </Card>

          <ManifestPanel
            available={pageState.data.available}
            registered={pageState.data.registered}
            onRegistered={refreshManifests}
            onUnauthenticated={onUnauthenticated}
          />

          <RunConfigForm
            options={pageState.data.options}
            manifests={pageState.data.registered}
            onCreated={() => {
              setRunsPage(1);
              loadRuns(false);
            }}
            onUnauthenticated={onUnauthenticated}
          />
        </>
      ) : null}

      <Card
        as="section"
        padding="compact"
        className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
        aria-labelledby="runs-heading"
      >
        <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2 [&>h2]:mb-0">
          <h2 id="runs-heading">Daftar Run Benchmark</h2>
          {hasActiveRun ? <p className="field-hint">Memperbarui status otomatis setiap 3 detik…</p> : null}
        </div>

        {runsState.status === "loading" ? (
          <StateView state="loading" message="Memuat daftar run benchmark…" />
        ) : null}
        {runsState.status === "error" ? (
          <StateView state="error" message={runsState.message} onRetry={() => loadRuns(false)} />
        ) : null}
        {runsState.status === "ready" && runsState.data.items.length === 0 ? (
          <StateView state="empty" message="Belum ada run benchmark." />
        ) : null}

        {runsState.status === "ready" && runsState.data.items.length > 0 ? (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <caption className="visually-hidden">Daftar run benchmark, halaman {runsPage}</caption>
                <thead>
                  <tr>
                    <th scope="col">Run</th>
                    <th scope="col">Status</th>
                    <th scope="col">Kemajuan</th>
                    <th scope="col">Konfigurasi</th>
                    <th scope="col">Pelaku &amp; Waktu</th>
                  </tr>
                </thead>
                <tbody>
                  {runsState.data.items.map((run) => {
                    const simText = simulationBannerText(run.is_simulated, run.simulation_label);
                    return (
                      <tr key={run.id}>
                        <td data-label="Run" className="cell-primary">
                          <Link to={`/benchmark/${run.id}`}>
                            {run.conditions.join(" + ")} · {run.mode}
                          </Link>
                          {simText ? <span className="simulasi-label mt-1 inline-block">{simText}</span> : null}
                        </td>
                        <td data-label="Status">
                          <span className={`benchmark-status benchmark-status-${run.status.toLowerCase()}`}>
                            {RUN_STATUS_LABELS[run.status]}
                          </span>
                        </td>
                        <td data-label="Kemajuan">
                          {run.progress.done} / {run.progress.total}
                        </td>
                        <td data-label="Konfigurasi">
                          k={run.k_values.join(",")} · {run.fusion.method} · {run.adapter.kind}
                        </td>
                        <td data-label="Pelaku & Waktu">
                          {run.created_by.display_name}
                          <span className="cell-sub">{formatWib(run.created_at)}</span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {totalRunPages > 1 ? (
              <nav className="pagination card" aria-label="Halaman daftar run">
                <button
                  type="button"
                  className="button-secondary"
                  disabled={runsPage <= 1}
                  onClick={() => setRunsPage(runsPage - 1)}
                >
                  Sebelumnya
                </button>
                <span>
                  Halaman {runsPage} dari {totalRunPages}
                </span>
                <button
                  type="button"
                  className="button-secondary"
                  disabled={runsPage >= totalRunPages}
                  onClick={() => setRunsPage(runsPage + 1)}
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
