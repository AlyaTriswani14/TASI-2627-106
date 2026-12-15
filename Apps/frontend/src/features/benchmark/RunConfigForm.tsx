// Formulir konfigurasi run benchmark hanya dari pilihan sah `/api/benchmark/options` (T115, FR-042).
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Card } from "../../components/Card";
import { ApiError } from "../../lib/api";
import { createBenchmarkRun } from "./api";
import { ADAPTER_STATUS_LABELS, runSubmissionNotice } from "./benchmarkFormat";
import {
  type RunFormState,
  canSelectGlossaryFixture,
  defaultRunFormState,
  isAdapterSelectable,
  needsAdapter,
  toRunCreateBody,
  validateRunForm,
} from "./runConfig";
import type {
  BenchmarkOptions,
  BenchmarkRunDetail,
  Condition,
  DevManifest,
  KValue,
} from "./types";

interface RunConfigFormProps {
  options: BenchmarkOptions;
  manifests: DevManifest[];
  onCreated: (run: BenchmarkRunDetail) => void;
  onUnauthenticated: () => void;
}

export function RunConfigForm({
  options,
  manifests,
  onCreated,
  onUnauthenticated,
}: RunConfigFormProps) {
  const devManifests = manifests.filter((m) => m.kind === "PENGEMBANGAN");
  const [form, setForm] = useState<RunFormState>(() =>
    defaultRunFormState(options, devManifests[0]?.id ?? ""),
  );
  const [errors, setErrors] = useState<Partial<Record<keyof RunFormState, string>>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [createdRun, setCreatedRun] = useState<BenchmarkRunDetail | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const idempotencyKeyRef = useRef<string>(crypto.randomUUID());

  useEffect(() => {
    if (!form.manifest_id && devManifests.length > 0) {
      setForm((prev) => ({ ...prev, manifest_id: devManifests[0].id }));
    }
  }, [devManifests, form.manifest_id]);

  function updateForm(patch: Partial<RunFormState>) {
    idempotencyKeyRef.current = crypto.randomUUID();
    setCreatedRun(null);
    setForm((prev) => ({ ...prev, ...patch }));
  }

  function toggleCondition(cond: Condition) {
    const next = form.conditions.includes(cond)
      ? form.conditions.filter((c) => c !== cond)
      : [...form.conditions, cond];
    updateForm({ conditions: next });
  }

  function toggleK(k: KValue) {
    const next = form.k_values.includes(k)
      ? form.k_values.filter((v) => v !== k)
      : [...form.k_values, k];
    updateForm({ k_values: next });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const validationErrors = validateRunForm(form, options);
    setErrors(validationErrors);
    setSubmitError(null);
    setCreatedRun(null);
    if (Object.keys(validationErrors).length > 0) return;

    setSubmitting(true);
    try {
      const run = await createBenchmarkRun(toRunCreateBody(form), idempotencyKeyRef.current);
      idempotencyKeyRef.current = crypto.randomUUID();
      setCreatedRun(run);
      onCreated(run);
    } catch (error: unknown) {
      if (error instanceof ApiError) {
        if (error.kind === "UNAUTHENTICATED") {
          onUnauthenticated();
          return;
        }
        setSubmitError(error.message);
      } else {
        setSubmitError("Gagal memulai run benchmark.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  const useAdapter = needsAdapter(form.conditions);
  const hasFixtureGlossary = canSelectGlossaryFixture(options);

  return (
    <Card
      as="section"
      padding="compact"
      className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
      aria-labelledby="run-form-heading"
    >
      <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2 [&>h2]:mb-0">
        <h2 id="run-form-heading">Mulai Run Benchmark</h2>
        <p className="field-hint">
          Konfigurasi dibekukan saat dikirim. Pemeriksaan awal berjalan sebelum run masuk antrean.
        </p>
      </div>

      {submitError ? (
        <div className="state-view state-error benchmark-alert" role="alert">
          <p>{submitError}</p>
        </div>
      ) : null}

      {(() => {
        const notice = createdRun ? runSubmissionNotice(createdRun) : null;
        if (!notice) return null;
        if (notice.kind === "error") {
          return (
            <div className="state-view state-error benchmark-alert" role="alert">
              <p>
                <strong>{notice.title}</strong>
              </p>
              {notice.reasons.length > 0 ? (
                <ul className="mt-2 mb-0 list-disc pl-5">
                  {notice.reasons.map((r) => (
                    <li key={r.code}>
                      <strong>{r.code}</strong>: {r.message}
                    </li>
                  ))}
                </ul>
              ) : null}
              <p>
                <Link to={notice.linkTo}>{notice.linkLabel}</Link>
              </p>
            </div>
          );
        }
        return (
          <div className="alert alert-success benchmark-alert" role="status">
            <p>
              {notice.title} <Link to={notice.linkTo}>{notice.linkLabel}</Link>
            </p>
          </div>
        );
      })()}

      <form onSubmit={submit}>
        <div className="mb-4 grid grid-cols-1 gap-x-4 gap-y-3 min-[720px]:grid-cols-2">
          <div className="field">
            <label htmlFor="bf-manifest">Manifest pengembangan terdaftar</label>
            <select
              id="bf-manifest"
              value={form.manifest_id}
              onChange={(e) => updateForm({ manifest_id: e.target.value })}
              disabled={devManifests.length === 0 || submitting}
            >
              {devManifests.length === 0 ? (
                <option value="">Daftarkan manifest pengembangan terlebih dahulu</option>
              ) : null}
              {devManifests.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.filename} ({m.dataset_label}, {m.record_count} record)
                </option>
              ))}
            </select>
            {errors.manifest_id ? <p className="field-error">{errors.manifest_id}</p> : null}
          </div>

          <fieldset className="field">
            <legend>Kondisi eksperimen</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {options.conditions.map((cond) => (
                <label key={cond} className="checkbox">
                  <input
                    type="checkbox"
                    checked={form.conditions.includes(cond)}
                    onChange={() => toggleCondition(cond)}
                    disabled={submitting}
                  />
                  <span>{cond}</span>
                </label>
              ))}
            </div>
            {errors.conditions ? <p className="field-error">{errors.conditions}</p> : null}
          </fieldset>

          <fieldset className="field">
            <legend>Nilai k kandidat</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {options.k_values.map((k) => (
                <label key={k} className="checkbox">
                  <input
                    type="checkbox"
                    checked={form.k_values.includes(k)}
                    onChange={() => toggleK(k)}
                    disabled={submitting}
                  />
                  <span>k = {k}</span>
                </label>
              ))}
            </div>
            {errors.k_values ? <p className="field-error">{errors.k_values}</p> : null}
          </fieldset>

          <div className="field">
            <label htmlFor="bf-retrieval-mode">Mode retrieval</label>
            <select
              id="bf-retrieval-mode"
              value={form.retrieval_mode}
              onChange={(e) => updateForm({ retrieval_mode: e.target.value as RunFormState["retrieval_mode"] })}
              disabled={submitting}
            >
              {options.retrieval_modes.map((m) => (
                <option key={m} value={m}>
                  {m === "HIBRIDA" ? "Hibrida (BM25 + embedding)" : "BM25 saja"}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="bf-fusion">Metode fusi</label>
            <select
              id="bf-fusion"
              value={form.fusion_method}
              onChange={(e) => updateForm({ fusion_method: e.target.value as RunFormState["fusion_method"] })}
              disabled={submitting}
            >
              {options.fusion_methods.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </div>

          {form.fusion_method === "RRF" ? (
            <div className="field">
              <label htmlFor="bf-rrf-c">Konstanta RRF (c)</label>
              <input
                id="bf-rrf-c"
                type="number"
                min={1}
                max={1000}
                value={form.rrf_c}
                onChange={(e) => updateForm({ rrf_c: Number(e.target.value) })}
                disabled={submitting}
              />
            </div>
          ) : (
            <div className="field">
              <label htmlFor="bf-weight">Bobot BM25 fusi linear (0–1)</label>
              <input
                id="bf-weight"
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={form.linear_weight_bm25}
                onChange={(e) => updateForm({ linear_weight_bm25: Number(e.target.value) })}
                disabled={submitting}
              />
            </div>
          )}

          <div className="field">
            <label htmlFor="bf-pool">Ukuran pool fusi</label>
            <input
              id="bf-pool"
              type="number"
              min={5}
              max={500}
              value={form.pool_size}
              onChange={(e) => updateForm({ pool_size: Number(e.target.value) })}
              disabled={submitting}
            />
            {errors.pool_size ? <p className="field-error">{errors.pool_size}</p> : null}
          </div>

          <div className="field">
            <label htmlFor="bf-adapter">Adapter model</label>
            <select
              id="bf-adapter"
              value={form.adapter_kind}
              onChange={(e) => updateForm({ adapter_kind: e.target.value as RunFormState["adapter_kind"] })}
              disabled={!useAdapter || submitting}
            >
              {options.adapters.map((a) => (
                <option key={a.kind} value={a.kind} disabled={!isAdapterSelectable(a)}>
                  {a.kind} ({ADAPTER_STATUS_LABELS[a.status] ?? a.status})
                </option>
              ))}
            </select>
            {!useAdapter ? <p className="field-hint">B0 tidak memakai adapter model.</p> : null}
            {errors.adapter_kind ? <p className="field-error">{errors.adapter_kind}</p> : null}
          </div>

          {useAdapter && form.adapter_kind === "SIMULASI" ? (
            <div className="field">
              <label htmlFor="bf-scenario">Skenario simulasi</label>
              <select
                id="bf-scenario"
                value={form.simulation_scenario}
                onChange={(e) => updateForm({ simulation_scenario: e.target.value })}
                disabled={submitting}
              >
                {options.simulation_scenarios.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          {useAdapter ? (
            <div className="field">
              <label htmlFor="bf-prompt">Berkas prompt</label>
              <select
                id="bf-prompt"
                value={form.prompt_file}
                onChange={(e) => updateForm({ prompt_file: e.target.value })}
                disabled={submitting}
              >
                {options.prompts.map((p) => (
                  <option key={p.file} value={p.file}>
                    {p.file} ({p.conditions.join(", ")})
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          {useAdapter ? (
            <>
              <div className="field">
                <label htmlFor="bf-temp">Temperatur utama</label>
                <input
                  id="bf-temp"
                  type="number"
                  min={0}
                  max={2}
                  step={0.1}
                  value={form.temperature}
                  onChange={(e) => updateForm({ temperature: Number(e.target.value) })}
                  disabled={submitting}
                />
              </div>

              <div className="field">
                <label htmlFor="bf-repeats">Ulangan temp 0 (0–{options.limits.repeats_max})</label>
                <input
                  id="bf-repeats"
                  type="number"
                  min={0}
                  max={options.limits.repeats_max}
                  value={form.repeats}
                  onChange={(e) => updateForm({ repeats: Number(e.target.value) })}
                  disabled={submitting}
                />
              </div>

              <div className="field">
                <label htmlFor="bf-samples">Sampel konsistensi (0–{options.limits.samples_max})</label>
                <input
                  id="bf-samples"
                  type="number"
                  min={0}
                  max={options.limits.samples_max}
                  value={form.consistency_samples}
                  onChange={(e) => updateForm({ consistency_samples: Number(e.target.value) })}
                  disabled={submitting}
                />
              </div>

              {form.consistency_samples > 0 ? (
                <div className="field">
                  <label htmlFor="bf-sample-temp">Temperatur sampel (&gt; 0)</label>
                  <input
                    id="bf-sample-temp"
                    type="number"
                    min={0.1}
                    max={2}
                    step={0.1}
                    value={form.sample_temperature}
                    onChange={(e) => updateForm({ sample_temperature: Number(e.target.value) })}
                    disabled={submitting}
                  />
                  {errors.sample_temperature ? (
                    <p className="field-error">{errors.sample_temperature}</p>
                  ) : null}
                </div>
              ) : null}
            </>
          ) : null}

          {form.conditions.includes("P2b") ? (
            <>
              <div className="field">
                <label htmlFor="bf-fewshot">Jumlah contoh P2b</label>
                <select
                  id="bf-fewshot"
                  value={form.fewshot_count ?? ""}
                  onChange={(e) =>
                    updateForm({ fewshot_count: e.target.value ? Number(e.target.value) : null })
                  }
                  disabled={submitting}
                >
                  <option value="">Pilih jumlah</option>
                  {options.fewshot_counts.map((c) => (
                    <option key={c} value={c}>
                      {c} contoh
                    </option>
                  ))}
                </select>
                {errors.fewshot_count ? <p className="field-error">{errors.fewshot_count}</p> : null}
              </div>

              <div className="field">
                <label htmlFor="bf-seed">Benih contoh P2b</label>
                <input
                  id="bf-seed"
                  type="number"
                  min={0}
                  value={form.fewshot_seed}
                  onChange={(e) => updateForm({ fewshot_seed: e.target.value })}
                  disabled={submitting}
                />
              </div>
            </>
          ) : null}

          {form.conditions.includes("P2a") ? (
            <div className="field">
              <label htmlFor="bf-glossary">Sumber glosarium P2a</label>
              <select
                id="bf-glossary"
                value={form.glossary_source}
                onChange={(e) =>
                  updateForm({ glossary_source: e.target.value as RunFormState["glossary_source"] })
                }
                disabled={submitting}
              >
                <option value="AKTIF">Aturan dinas aktif (menunggu dokumen dinas)</option>
                {hasFixtureGlossary ? (
                  <option value="FIXTURE">
                    Fixture uji ({options.glossary_fixtures[0].file})
                  </option>
                ) : null}
              </select>
              {errors.glossary_source ? <p className="field-error">{errors.glossary_source}</p> : null}
            </div>
          ) : null}

          <div className="field">
            <label htmlFor="bf-timeout">Batas waktu detik (1–{options.limits.timeout_seconds_max})</label>
            <input
              id="bf-timeout"
              type="number"
              min={1}
              max={options.limits.timeout_seconds_max}
              value={form.timeout_seconds}
              onChange={(e) => updateForm({ timeout_seconds: Number(e.target.value) })}
              disabled={submitting}
            />
          </div>

          <div className="field">
            <label htmlFor="bf-retries">Retry maksimum (0–{options.limits.max_retries_max})</label>
            <input
              id="bf-retries"
              type="number"
              min={0}
              max={options.limits.max_retries_max}
              value={form.max_retries}
              onChange={(e) => updateForm({ max_retries: Number(e.target.value) })}
              disabled={submitting}
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="submit" className="w-full md:w-auto" disabled={submitting || devManifests.length === 0}>
            {submitting ? "Mengirim run…" : "Mulai Run Benchmark"}
          </button>
        </div>
      </form>
    </Card>
  );
}
