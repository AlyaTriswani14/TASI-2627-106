// Tipe data fitur Benchmark Pengembangan (contracts/api.md §3.1–§3.8, T113).

export type Condition = "B0" | "B1" | "P1" | "P2a" | "P2b";
export type KValue = 5 | 10 | 20;
export type FusionMethod = "RRF" | "LINEAR";
export type RetrievalMode = "HIBRIDA" | "BM25_SAJA";
export type AdapterKind = "SIMULASI" | "OPEN_WEIGHT_LOKAL" | "PROPRIETARY";
export type RunStatus = "ANTRE" | "BERJALAN" | "SELESAI" | "GAGAL" | "DITOLAK";
export type ManifestDirectory = "synthetic" | "benchmark-local";
export type ManifestKind = "PENGEMBANGAN" | "DAFTAR_ID_UJI";

export interface AdapterOption {
  kind: AdapterKind;
  name: string | null;
  status: string;
}

export interface PromptOption {
  file: string;
  sha256: string;
  conditions: string[];
}

export interface DinasRuleOption {
  kind: string;
  status: string;
  version_label: string;
}

export interface GlossaryFixtureOption {
  file: string;
  label: string;
}

export interface BenchmarkOptions {
  mode: string;
  vector_backend: string | null;
  kbli: { version_label: string; pdf_match_status: string } | null;
  indexes: {
    bm25: { id: string; content_sha256: string } | null;
    embedding: { id: string; model_name: string; is_simulated: boolean } | null;
  };
  adapters: AdapterOption[];
  simulation_scenarios: string[];
  conditions: Condition[];
  k_values: KValue[];
  fusion_methods: FusionMethod[];
  retrieval_modes: RetrievalMode[];
  fewshot_counts: number[];
  prompts: PromptOption[];
  dinas_rules: DinasRuleOption[];
  glossary_fixtures: GlossaryFixtureOption[];
  limits: {
    timeout_seconds_max: number;
    max_retries_max: number;
    repeats_max: number;
    samples_max: number;
  };
}

export interface AvailableManifestItem {
  directory: ManifestDirectory;
  filename: string;
  registered: boolean;
}

export interface UserRef {
  id: string;
  display_name: string;
}

export interface DevManifest {
  id: string;
  kind: ManifestKind;
  filename: string;
  directory_key: ManifestDirectory;
  sha256: string;
  record_count: number;
  dataset_label: string;
  labels_available: boolean | null;
  warnings: string[];
  registered_by: UserRef;
  registered_at: string;
  is_active: boolean;
}

export interface ManifestViolation {
  code: string;
  message: string;
  record_ids: string[];
  total: number;
}

export type MetricValue =
  | { value: number; n: number }
  | { status: "LABEL_BELUM_TERSEDIA" | "BELUM_TERSEDIA"; n: number };

export interface ConfigSummary {
  config_key: string;
  condition: string;
  k: number | null;
  fusion: string | null;
  recall_at_k_major: MetricValue;
  acc1_major: MetricValue;
  acc1_class: MetricValue;
  failures: Record<string, number>;
  abstain: number;
  hallucination: { value: number | null; status?: string; n: number; parse_failures?: number };
  latency_ms: { median: number | null; p95: number | null; n: number };
  tokens: { in: number | null; out: number | null; null_reason: string | null };
  cost: { value: number | null; null_reason: string | null };
  meets_selection_rule: boolean;
}

export interface SelectionRule {
  text: string;
  marked: string[];
  none_met: boolean;
}

export interface RunSummary {
  evaluation_set: {
    n_total: number;
    n_excluded: Record<string, number>;
    n_effective: number;
  };
  configs: ConfigSummary[];
  selection_rule: SelectionRule;
}

export interface BenchmarkRunListItem {
  id: string;
  status: RunStatus;
  mode: string;
  conditions: Condition[];
  k_values: KValue[];
  fusion: { method: FusionMethod; rrf_c?: number | null; linear_weight_bm25?: number | null; pool_size: number };
  adapter: { kind: AdapterKind; simulation_scenario?: string | null };
  is_simulated: boolean;
  simulation_label: string | null;
  progress: { done: number; total: number };
  created_by: UserRef;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface BenchmarkRunDetail {
  id: string;
  status: RunStatus;
  mode: string;
  config: Record<string, unknown>;
  config_sha256: string;
  manifest: { id: string; filename: string; sha256: string; dataset_label: string };
  is_simulated: boolean;
  simulation_label: string | null;
  rejection_reasons: { code: string; message: string }[];
  error_summary: string | null;
  progress: { done: number; total: number };
  summary: RunSummary | null;
  created_by: UserRef;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface BenchmarkRecordItem {
  id: string;
  config_key: string;
  record_id: string;
  payload: { jenis_usaha?: string | null; deskripsi_produk?: string | null; kecamatan?: string | null };
  masking_counts: Record<string, number>;
  retrieval_status: string;
  candidates: { rank: number; code: string; title?: string | null; fused_score: number }[];
  raw_output: string | null;
  raw_output_masking_counts: Record<string, number>;
  violations: string[];
  predicted_class: string | null;
  predicted_major_group: string | null;
  output_status: string | null;
  is_abstain: boolean;
  label_major_group: string | null;
  label_class: string | null;
  exclusion_reason: string | null;
  created_at: string;
}

export interface ModelCallItem {
  id: string;
  record_id: string | null;
  config_key: string | null;
  call_kind: string;
  attempt: number;
  sample_index: number | null;
  adapter_kind: string;
  adapter_name: string;
  model_version: string;
  params: Record<string, unknown>;
  status: string;
  duration_ms: number;
  tokens_in: number | null;
  tokens_out: number | null;
  token_null_reason: string | null;
  cost: string | number | null;
  cost_currency: string | null;
  tariff_ref: string | null;
  cost_null_reason: string | null;
  cache_used: boolean;
  created_at: string;
}

export interface BenchmarkRunCreateBody {
  manifest_id: string;
  conditions: Condition[];
  k_values: KValue[];
  fusion: {
    method: FusionMethod;
    rrf_c: number | null;
    linear_weight_bm25: number | null;
    pool_size: number;
  };
  retrieval_mode: RetrievalMode;
  adapter: { kind: AdapterKind; simulation_scenario: string | null };
  prompt_file: string | null;
  temperature: number;
  repeats: number;
  consistency_samples: number;
  sample_temperature: number | null;
  fewshot_count: number | null;
  fewshot_seed: number | null;
  glossary: { source: "AKTIF" | "FIXTURE"; fixture_file?: string | null };
  timeout_seconds: number;
  max_retries: number;
}
