import { describe, expect, it } from "vitest";
import {
  canSelectGlossaryFixture,
  defaultRunFormState,
  isAdapterSelectable,
  needsAdapter,
  validateRunForm,
} from "./runConfig";
import type { BenchmarkOptions } from "./types";

const BASE_OPTIONS: BenchmarkOptions = {
  mode: "demo",
  vector_backend: "python",
  kbli: { version_label: "KBLI 2025", pdf_match_status: "BELUM_DICOCOKKAN" },
  indexes: {
    bm25: { id: "bm25-1", content_sha256: "abc" },
    embedding: { id: "emb-1", model_name: "simulasi-hash-v1", is_simulated: true },
  },
  adapters: [
    { kind: "SIMULASI", name: "simulasi-v1", status: "SIAP" },
    { kind: "OPEN_WEIGHT_LOKAL", name: null, status: "TIDAK_DIKONFIGURASI" },
    { kind: "PROPRIETARY", name: null, status: "TIDAK_DIKONFIGURASI" },
  ],
  simulation_scenarios: [
    "NORMAL",
    "JSON_RUSAK",
    "KODE_LUAR_KAMUS",
    "KODE_LUAR_KANDIDAT",
    "HIERARKI_SALAH",
    "ALASAN_PANJANG",
    "TIMEOUT_SEKALI",
    "TANPA_TOKEN",
    "ABSTAIN",
  ],
  conditions: ["B0", "B1", "P1", "P2a", "P2b"],
  k_values: [5, 10, 20],
  fusion_methods: ["RRF", "LINEAR"],
  retrieval_modes: ["HIBRIDA", "BM25_SAJA"],
  fewshot_counts: [3, 5, 8],
  prompts: [
    { file: "kbli-p1-v0.txt", sha256: "p1sha", conditions: ["P1", "P2a", "P2b"] },
    { file: "kbli-b1-v0.txt", sha256: "b1sha", conditions: ["B1"] },
  ],
  dinas_rules: [
    { kind: "GLOSARIUM_P2A", status: "MENUNGGU_DOKUMEN_DINAS", version_label: "menunggu-dokumen-dinas" },
    { kind: "ATURAN_PENGODEAN_KBLI", status: "MENUNGGU_DOKUMEN_DINAS", version_label: "menunggu-dokumen-dinas" },
    { kind: "PADANAN_KLASTER", status: "MENUNGGU_DOKUMEN_DINAS", version_label: "menunggu-dokumen-dinas" },
  ],
  glossary_fixtures: [],
  limits: { timeout_seconds_max: 300, max_retries_max: 5, repeats_max: 3, samples_max: 5 },
};

describe("runConfig (T100)", () => {
  it("hanya memakai pilihan sah dari options", () => {
    const state = defaultRunFormState(BASE_OPTIONS, "manifest-1");
    expect(BASE_OPTIONS.conditions).toContain(state.conditions[0]);
    expect(BASE_OPTIONS.k_values).toContain(state.k_values[0]);
    expect(BASE_OPTIONS.fusion_methods).toContain(state.fusion_method);
    expect(state.prompt_file).toBe("kbli-p1-v0.txt");
  });

  it("mewajibkan fewshot_count saat P2b dipilih", () => {
    const state = defaultRunFormState(BASE_OPTIONS, "manifest-1");
    state.conditions = ["P2b"];
    state.fewshot_count = null;
    expect(validateRunForm(state, BASE_OPTIONS).fewshot_count).toBeTruthy();

    state.fewshot_count = 5;
    expect(validateRunForm(state, BASE_OPTIONS).fewshot_count).toBeUndefined();
  });

  it("menandai B0 saja tidak memerlukan adapter model", () => {
    expect(needsAdapter(["B0"])).toBe(false);
    expect(needsAdapter(["B0", "P1"])).toBe(true);
    expect(needsAdapter(["B1"])).toBe(true);
  });

  it("opsi fixture glosarium hanya tersedia bila glossary_fixtures ada", () => {
    expect(canSelectGlossaryFixture(BASE_OPTIONS)).toBe(false);
    const devOpts: BenchmarkOptions = {
      ...BASE_OPTIONS,
      mode: "development",
      glossary_fixtures: [{ file: "glosarium_uji_perangkat_lunak.json", label: "uji perangkat lunak" }],
    };
    expect(canSelectGlossaryFixture(devOpts)).toBe(true);
  });

  it("adapter berstatus TIDAK_DIKONFIGURASI tidak dapat dipilih", () => {
    expect(isAdapterSelectable(BASE_OPTIONS.adapters[0])).toBe(true);
    expect(isAdapterSelectable(BASE_OPTIONS.adapters[1])).toBe(false);
    expect(isAdapterSelectable(BASE_OPTIONS.adapters[2])).toBe(false);
  });
});
