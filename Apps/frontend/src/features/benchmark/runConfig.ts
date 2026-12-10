// Pembangun keadaan awal dan validasi formulir konfigurasi run benchmark (T113, FR-042).
import type {
  AdapterKind,
  AdapterOption,
  BenchmarkOptions,
  BenchmarkRunCreateBody,
  Condition,
  FusionMethod,
  KValue,
  RetrievalMode,
} from "./types";

export interface RunFormState {
  manifest_id: string;
  conditions: Condition[];
  k_values: KValue[];
  fusion_method: FusionMethod;
  rrf_c: number;
  linear_weight_bm25: number;
  pool_size: number;
  retrieval_mode: RetrievalMode;
  adapter_kind: AdapterKind;
  simulation_scenario: string;
  prompt_file: string;
  temperature: number;
  repeats: number;
  consistency_samples: number;
  sample_temperature: number;
  fewshot_count: number | null;
  fewshot_seed: string;
  glossary_source: "AKTIF" | "FIXTURE";
  glossary_fixture_file: string;
  timeout_seconds: number;
  max_retries: number;
}

export function needsAdapter(conditions: readonly Condition[]): boolean {
  return conditions.some((c) => c !== "B0");
}

export function isAdapterSelectable(adapter: AdapterOption): boolean {
  return adapter.status === "SIAP";
}

export function canSelectGlossaryFixture(options: BenchmarkOptions): boolean {
  return options.glossary_fixtures.length > 0;
}

export function defaultRunFormState(options: BenchmarkOptions, manifestId = ""): RunFormState {
  const readyAdapter = options.adapters.find(isAdapterSelectable)?.kind ?? "SIMULASI";
  const p1Prompt =
    options.prompts.find((p) => p.conditions.includes("P1"))?.file ??
    options.prompts[0]?.file ??
    "kbli-p1-v0.txt";
  return {
    manifest_id: manifestId,
    conditions: [options.conditions[0] ?? "B0"],
    k_values: [options.k_values[0] ?? 5],
    fusion_method: options.fusion_methods[0] ?? "RRF",
    rrf_c: 60,
    linear_weight_bm25: 0.5,
    pool_size: 100,
    retrieval_mode: options.retrieval_modes[0] ?? "HIBRIDA",
    adapter_kind: readyAdapter,
    simulation_scenario: options.simulation_scenarios[0] ?? "NORMAL",
    prompt_file: p1Prompt,
    temperature: 0,
    repeats: 0,
    consistency_samples: 0,
    sample_temperature: 0.7,
    fewshot_count: null,
    fewshot_seed: "20261210",
    glossary_source: "AKTIF",
    glossary_fixture_file: options.glossary_fixtures[0]?.file ?? "",
    timeout_seconds: Math.min(60, options.limits.timeout_seconds_max),
    max_retries: Math.min(2, options.limits.max_retries_max),
  };
}

export function validateRunForm(
  state: RunFormState,
  options: BenchmarkOptions,
): Partial<Record<keyof RunFormState, string>> {
  const errors: Partial<Record<keyof RunFormState, string>> = {};
  if (!state.manifest_id) errors.manifest_id = "Pilih manifest pengembangan terdaftar.";
  if (state.conditions.length === 0) errors.conditions = "Pilih minimal satu kondisi.";
  if (state.k_values.length === 0) errors.k_values = "Pilih minimal satu nilai k.";
  if (state.pool_size < Math.max(5, ...(state.k_values.length ? state.k_values : [5]))) {
    errors.pool_size = "Pool size harus ≥ nilai k terbesar.";
  }
  if (state.conditions.includes("P2b") && !state.fewshot_count) {
    errors.fewshot_count = "Jumlah contoh P2b wajib dipilih (3, 5, atau 8).";
  }
  if (state.consistency_samples > 0 && state.sample_temperature <= 0) {
    errors.sample_temperature = "Temperatur sampel harus lebih dari 0.";
  }
  if (state.glossary_source === "FIXTURE" && !canSelectGlossaryFixture(options)) {
    errors.glossary_source = "Fixture glosarium hanya tersedia pada mode development.";
  }
  if (needsAdapter(state.conditions)) {
    const chosen = options.adapters.find((a) => a.kind === state.adapter_kind);
    if (!chosen || !isAdapterSelectable(chosen)) {
      errors.adapter_kind = "Adapter model belum siap dipilih.";
    }
  }
  return errors;
}

export function toRunCreateBody(state: RunFormState): BenchmarkRunCreateBody {
  const usesP = state.conditions.some((c) => c === "P1" || c === "P2a" || c === "P2b");
  const usesB1 = state.conditions.includes("B1");
  return {
    manifest_id: state.manifest_id,
    conditions: state.conditions,
    k_values: state.k_values,
    fusion: {
      method: state.fusion_method,
      rrf_c: state.fusion_method === "RRF" ? state.rrf_c : null,
      linear_weight_bm25: state.fusion_method === "LINEAR" ? state.linear_weight_bm25 : null,
      pool_size: state.pool_size,
    },
    retrieval_mode: state.retrieval_mode,
    adapter: {
      kind: state.adapter_kind,
      simulation_scenario: state.adapter_kind === "SIMULASI" ? state.simulation_scenario : null,
    },
    prompt_file: usesP || usesB1 ? state.prompt_file : null,
    temperature: state.temperature,
    repeats: state.repeats,
    consistency_samples: state.consistency_samples,
    sample_temperature: state.consistency_samples > 0 ? state.sample_temperature : null,
    fewshot_count: state.conditions.includes("P2b") ? state.fewshot_count : null,
    fewshot_seed:
      state.conditions.includes("P2b") && state.fewshot_seed.trim()
        ? Number(state.fewshot_seed)
        : null,
    glossary:
      state.glossary_source === "FIXTURE"
        ? { source: "FIXTURE", fixture_file: state.glossary_fixture_file }
        : { source: "AKTIF" },
    timeout_seconds: state.timeout_seconds,
    max_retries: state.max_retries,
  };
}
