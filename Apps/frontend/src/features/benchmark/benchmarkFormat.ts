// Pemformatan status, metrik, label simulasi, aturan seleksi, dan config_key (T113, R16, R19).
import type {
  BenchmarkRunDetail,
  ConfigSummary,
  MetricValue,
  RunStatus,
  SelectionRule,
} from "./types";

export const SIMULATION_LABEL = "simulasi/sintetis — bukan hasil penelitian";

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  ANTRE: "Antre",
  BERJALAN: "Berjalan",
  SELESAI: "Selesai",
  GAGAL: "Gagal",
  DITOLAK: "Ditolak",
};

export const ADAPTER_STATUS_LABELS: Record<string, string> = {
  SIAP: "Siap",
  TIDAK_DIKONFIGURASI: "Tidak dikonfigurasi",
  BELUM_DIIMPLEMENTASI: "Belum diimplementasi",
};

export const DINAS_RULE_LABELS: Record<string, string> = {
  GLOSARIUM_P2A: "Glosarium P2a",
  ATURAN_PENGODEAN_KBLI: "Aturan pengodean KBLI",
  PADANAN_KLASTER: "Padanan klaster",
};

export const DINAS_STATUS_LABELS: Record<string, string> = {
  MENUNGGU_DOKUMEN_DINAS: "Menunggu dokumen dinas",
  TERISI: "Terisi",
};

export const EXCLUSION_LABELS: Record<string, string> = {
  INFORMASI_TIDAK_MEMADAI: "Informasi tidak memadai",
  CONTOH_P2B: "Contoh P2b",
  TANPA_LABEL: "Tanpa label",
};

export function formatMetric(metric: MetricValue | null | undefined): string {
  if (!metric) return `Belum tersedia (n = 0)`;
  if ("value" in metric && typeof metric.value === "number") {
    const pct = (metric.value * 100).toLocaleString("id-ID", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    return `${pct}% (n = ${metric.n})`;
  }
  const status = "status" in metric ? metric.status : "BELUM_TERSEDIA";
  const prefix = status === "LABEL_BELUM_TERSEDIA" ? "Label belum tersedia" : "Belum tersedia";
  return `${prefix} (n = ${metric.n})`;
}

export function simulationBannerText(
  isSimulated: boolean,
  simulationLabel: string | null,
): string | null {
  if (!isSimulated) return null;
  return simulationLabel || SIMULATION_LABEL;
}

export function selectionRuleText(rule: SelectionRule | null | undefined): string {
  if (!rule) return "Aturan seleksi belum dihitung.";
  if (rule.none_met || rule.marked.length === 0) {
    return `${rule.text}: tidak ada yang memenuhi ambang.`;
  }
  return `${rule.text}: ditandai pada ${rule.marked.join(", ")}.`;
}

export function buildConfigKey(
  condition: string,
  k: number | null,
  fusion: string | null,
): string {
  if (condition === "B1" || k === null) return condition;
  return `${condition}|k=${k}|${fusion ?? "RRF"}`;
}

export function formatTokenSummary(tokens: ConfigSummary["tokens"]): string {
  if (tokens.in !== null && tokens.out !== null) {
    return `${tokens.in} / ${tokens.out}`;
  }
  const reason = tokens.null_reason ?? "tidak diketahui";
  return `Total tidak dihitung (${reason})`;
}

export interface RunSubmissionNotice {
  kind: "error" | "success";
  title: string;
  reasons: { code: string; message: string }[];
  linkTo: string;
  linkLabel: string;
}

export function runSubmissionNotice(
  run: Pick<BenchmarkRunDetail, "id" | "status" | "rejection_reasons">,
): RunSubmissionNotice {
  if (run.status === "DITOLAK") {
    return {
      kind: "error",
      title: "Run ditolak pemeriksaan awal.",
      reasons: run.rejection_reasons,
      linkTo: `/benchmark/${run.id}`,
      linkLabel: "Lihat detail run",
    };
  }
  return {
    kind: "success",
    title: `Run dibuat dengan status ${RUN_STATUS_LABELS[run.status]}.`,
    reasons: [],
    linkTo: `/benchmark/${run.id}`,
    linkLabel: "Buka detail run",
  };
}

export function shortSha(sha: string): string {
  return sha.length > 12 ? `${sha.slice(0, 12)}…` : sha;
}
