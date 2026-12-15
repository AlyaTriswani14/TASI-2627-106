// Formulir tambah/ubah usaha (FR-009–FR-017, FR-006, US2, T062). Rute /umkm/baru dan
// /umkm/:id/ubah. Kecamatan/desa terkunci pada penugasan operator. Pesan klien dan `fields[]`
// server tampil di dekat isian; isian tetap di halaman saat gagal. Satu Idempotency-Key per
// tindakan simpan, dipakai ulang saat diulang tanpa perubahan isi (research R8).
// Isian hanya disimpan di state React (tanpa penyimpanan perangkat, FR-032).
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { Card } from "../../components/Card";
import { Field } from "../../components/Field";
import { IconMenuBook, IconSparkles } from "../../components/NavIcons";
import { PageHeader } from "../../components/PageHeader";
import { ScaleSummary } from "../../components/ScaleSummary";
import { SimulasiLabel } from "../../components/SimulasiLabel";
import { useScalePreview } from "../../components/useScalePreview";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib, newRequestKey } from "../../lib/format";
import {
  emptyFormValues,
  TEXT_LIMITS,
  toPayload,
  validateForm,
  type FieldName,
  type FormValues,
  type TriState,
} from "../../lib/validation";
import { useAuth } from "../auth/AuthProvider";
import { useAutosaveDraft, type InitialDraftState } from "../drafts/useAutosaveDraft";
import { DuplicateWarning } from "./DuplicateWarning";
import {
  STATUS_LABELS,
  type BusinessDetail,
  type DraftDetail,
  type DuplicateCandidate,
  type FormOptions,
  type Option,
} from "./types";
import { useFormOptions } from "./useFormOptions";

const triState = (value: boolean | null): TriState => (value === null ? "" : value ? "ya" : "tidak");
const str = (value: string | number | null) => (value === null ? "" : String(value));

function valuesFromDetail(b: BusinessDetail): FormValues {
  return {
    district_code: b.district_code,
    village_code: b.village_code,
    owner_name: str(b.owner_name),
    nik: str(b.nik),
    phone: str(b.phone),
    address: str(b.address),
    business_name: str(b.business_name),
    business_type_raw: str(b.business_type_raw),
    main_product_description: str(b.main_product_description),
    years_operating: str(b.years_operating),
    capital_idr: str(b.capital_idr),
    annual_sales_band: str(b.annual_sales_band),
    has_nib: triState(b.has_nib),
    nib: str(b.nib),
    has_pirt: triState(b.has_pirt),
    has_halal: triState(b.has_halal),
    marketing_channels: b.marketing_channels,
    training_history: b.training_history,
  };
}

// Label isian untuk ringkasan galat (tampilan saja; nama isian tidak berubah).
const FIELD_LABELS: Record<string, string> = {
  district_code: "Kecamatan",
  village_code: "Desa",
  owner_name: "Nama pengusaha",
  nik: "NIK",
  phone: "Nomor telepon",
  address: "Alamat",
  business_name: "Nama usaha",
  business_type_raw: "Jenis usaha",
  main_product_description: "Deskripsi produk utama",
  years_operating: "Lama usaha",
  capital_idr: "Modal",
  annual_sales_band: "Kisaran penjualan tahunan",
  has_nib: "Memiliki NIB",
  nib: "Nomor NIB",
  has_pirt: "Memiliki PIRT",
  has_halal: "Memiliki sertifikat halal",
  marketing_channels: "Saluran pemasaran",
  training_history: "Riwayat pelatihan",
  change_reason: "Alasan perubahan",
};
// Galat kecamatan ditampilkan pada isian desa (keduanya terkunci pada penugasan).
const anchorFor = (field: string) => (field === "district_code" ? "village_code" : field);

function mergeDraftValues(base: FormValues, raw: Record<string, unknown>): FormValues {
  const next = { ...base };
  for (const key of Object.keys(base) as FieldName[]) {
    const val = raw[key];
    if (key === "marketing_channels" || key === "training_history") {
      if (Array.isArray(val)) next[key] = val.map(String);
    } else if (key === "has_nib" || key === "has_pirt" || key === "has_halal") {
      if (val === "ya" || val === "tidak" || val === "") next[key] = val;
      else if (val === true) next[key] = "ya";
      else if (val === false) next[key] = "tidak";
    } else if (typeof val === "string" || typeof val === "number") {
      next[key] = String(val);
    }
  }
  return next;
}

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | {
      status: "ready";
      values: FormValues;
      business: BusinessDetail | null;
      initialDraft: InitialDraftState | null;
    };

export function BusinessFormPage() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const draftIdParam = searchParams.get("draftId");
  const isEdit = id !== undefined;
  const navigate = useNavigate();
  const { state: auth, markSessionExpired } = useAuth();
  const user = auth.status === "ready" ? auth.user : null;
  const formOptions = useFormOptions();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    if (!user?.village) return;
    const assignedDistrict = user.village.district_code;
    const assignedVillage = user.village.code;

    if (!isEdit && !draftIdParam) {
      setLoad({
        status: "ready",
        business: null,
        initialDraft: null,
        values: {
          ...emptyFormValues(),
          district_code: assignedDistrict,
          village_code: assignedVillage,
        },
      });
      return;
    }

    setLoad({ status: "loading" });
    const businessReq = isEdit
      ? apiRequest<BusinessDetail>(`/api/businesses/${id}`)
      : Promise.resolve(null);
    const draftReq = draftIdParam
      ? apiRequest<DraftDetail>(`/api/drafts/${draftIdParam}`)
      : Promise.resolve(null);

    Promise.all([businessReq, draftReq])
      .then(([business, draft]) => {
        const base = business
          ? valuesFromDetail(business)
          : {
              ...emptyFormValues(),
              district_code: assignedDistrict,
              village_code: assignedVillage,
            };
        const values = draft
          ? {
              ...mergeDraftValues(base, draft.values),
              district_code: business ? business.district_code : assignedDistrict,
              village_code: business ? business.village_code : assignedVillage,
            }
          : base;
        const initialDraft: InitialDraftState | null = draft
          ? {
              id: draft.id,
              revision: draft.revision,
              updatedAt: draft.updated_at,
              warnings: draft.warnings,
            }
          : null;
        setLoad({ status: "ready", business, values, initialDraft });
      })
      .catch((error: unknown) =>
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat data." }),
      );
  }, [id, isEdit, draftIdParam, user]);

  if (user?.role !== "OPERATOR_DESA" || !user.village) {
    return <StateView state="error" message="Peran Anda tidak memiliki akses ke halaman atau tindakan ini." />;
  }
  if (formOptions.status === "error") {
    return <StateView state="error" message={formOptions.message} onRetry={formOptions.reload} />;
  }
  if (load.status === "error") return <StateView state="error" message={load.message} />;
  if (load.status === "loading" || formOptions.status === "loading") {
    return <StateView state="loading" message="Memuat formulir…" />;
  }

  return (
    <BusinessForm
      key={`${load.business?.revision ?? "baru"}-${load.initialDraft?.id ?? "none"}`}
      initial={load.values}
      business={load.business}
      initialDraft={load.initialDraft}
      options={formOptions.options}
      villageLabel={load.business ? load.business.village_name : user.village.name}
      districtLabel={load.business ? load.business.district_name : user.village.district_name}
      onSessionExpired={markSessionExpired}
      onSaved={(saved, notice) => navigate(`/umkm/${saved.id}`, { state: { notice } })}
    />
  );
}

interface BusinessFormProps {
  initial: FormValues;
  business: BusinessDetail | null;
  initialDraft: InitialDraftState | null;
  options: FormOptions;
  villageLabel: string;
  districtLabel: string;
  onSessionExpired: () => void;
  onSaved: (business: BusinessDetail, notice: string) => void;
}

function BusinessForm({
  initial,
  business,
  initialDraft,
  options,
  villageLabel,
  districtLabel,
  onSessionExpired,
  onSaved,
}: BusinessFormProps) {
  const { showToast } = useToast();
  const [values, setValues] = useState<FormValues>(initial);
  const [changeSeq, setChangeSeq] = useState(0);
  const [changeReason, setChangeReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<{ message: string; conflict: boolean } | null>(null);
  const [duplicatePrompt, setDuplicatePrompt] = useState<{
    message: string;
    candidates: DuplicateCandidate[];
  } | null>(null);
  const [duplicateError, setDuplicateError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);
  const summaryRef = useRef<HTMLDivElement>(null);
  const required = new Set(options.required_submit_fields);
  const scalePreview = useScalePreview(values.capital_idr, values.annual_sales_band);
  const backTo = business ? `/umkm/${business.id}` : "/umkm";

  const draft = useAutosaveDraft({
    values,
    changeSeq,
    businessId: business?.id ?? null,
    baseRevision: business?.revision ?? null,
    initialDraft,
    disabled: submitting,
    onSessionExpired,
  });

  // Setelah simpan gagal, fokus pindah ke ringkasan galat di atas formulir.
  useEffect(() => {
    if (failure) summaryRef.current?.focus();
  }, [failure]);

  // Hubungkan isian yang salah dengan pesannya untuk pembaca layar.
  const invalid = (field: string) =>
    errors[field] ? { "aria-invalid": true as const, "aria-describedby": `${field}-error` } : {};

  function update<K extends FieldName>(field: K, value: FormValues[K]) {
    keyRef.current = null; // isi berubah: tindakan simpan baru dengan kunci baru
    setDuplicatePrompt(null);
    setDuplicateError(null);
    setValues((current) => ({ ...current, [field]: value }));
    setChangeSeq((seq) => seq + 1);
  }

  function toggle(field: "marketing_channels" | "training_history", code: string) {
    const current = values[field];
    update(field, current.includes(code) ? current.filter((c) => c !== code) : [...current, code]);
  }

  async function submitForm(duplicateAck?: { candidate_ids: string[]; explanation: string }) {
    setFailure(null);
    setDuplicateError(null);
    const found = validateForm(values, {
      requiredFields: options.required_submit_fields,
      annualSalesBands: options.annual_sales_bands.map((o) => o.code),
      marketingChannels: options.marketing_channels.map((o) => o.code),
      trainingHistory: options.training_history.map((o) => o.code),
    });
    setErrors(found as Record<string, string>);
    if (Object.keys(found).length > 0) {
      setDuplicatePrompt(null);
      const validationMsg = "Periksa kembali isian yang ditandai.";
      setFailure({ message: validationMsg, conflict: false });
      showToast(validationMsg, "error", "Data belum tersimpan.");
      return;
    }

    // Pengiriman dengan duplicate_ack wajib memakai Idempotency-Key baru (contracts §3.4).
    const requestKey = duplicateAck ? newRequestKey() : (keyRef.current ?? newRequestKey());
    keyRef.current = requestKey;
    setSubmitting(true);
    try {
      const body: Record<string, unknown> = { ...toPayload(values) };
      if (business) {
        body.revision = business.revision;
        if (changeReason) body.change_reason = changeReason;
      }
      if (draft.draftId) {
        body.draft_id = draft.draftId;
      }
      if (duplicateAck) {
        body.duplicate_ack = duplicateAck;
      }
      const saved = await apiRequest<BusinessDetail>(business ? `/api/businesses/${business.id}` : "/api/businesses", {
        method: business ? "PUT" : "POST",
        body,
        idempotencyKey: requestKey,
      });
      keyRef.current = null;
      setDuplicatePrompt(null);
      onSaved(saved, business ? "Perubahan data usaha berhasil disimpan." : "Data usaha berhasil disimpan.");
    } catch (error) {
      if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
        onSessionExpired();
      } else if (error instanceof ApiError && error.kind === "DUPLICATE_REVIEW_REQUIRED") {
        keyRef.current = null;
        setDuplicatePrompt({
          message: error.message,
          candidates: (error.candidates ?? []) as DuplicateCandidate[],
        });
        showToast("Ditemukan kemungkinan usaha duplikat. Periksa bagian bawah formulir.", "warning");
      } else if (error instanceof ApiError) {
        const dupField = error.fields.find((f) => f.field === "duplicate_ack.explanation");
        if (dupField && duplicatePrompt) {
          keyRef.current = null;
          setDuplicateError(dupField.message);
          showToast(dupField.message, "error", "Penjelasan duplikat diperlukan.");
        } else {
          setDuplicatePrompt(null);
          setErrors(Object.fromEntries(error.fields.map((f) => [f.field, f.message])));
          setFailure({ message: error.message, conflict: error.kind === "REVISION_CONFLICT" });
          showToast(error.message, "error", "Data belum tersimpan.");
        }
      } else {
        const unexpected = "Terjadi kesalahan yang tidak terduga. Coba lagi.";
        setFailure({ message: unexpected, conflict: false });
        showToast(unexpected, "error", "Data belum tersimpan.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    await submitForm();
  }

  const text = (
    field: keyof typeof TEXT_LIMITS,
    label: string,
    multiline = false,
    hint?: string,
    placeholder?: string,
  ) => (
    <Field id={field} label={label} required={required.has(field)} error={errors[field]} hint={hint}>
      {multiline ? (
        <textarea
          id={field}
          rows={3}
          placeholder={placeholder}
          value={values[field]}
          onChange={(e) => update(field, e.target.value)}
          {...invalid(field)}
        />
      ) : (
        <input
          id={field}
          type="text"
          placeholder={placeholder}
          value={values[field]}
          onChange={(e) => update(field, e.target.value)}
          {...invalid(field)}
        />
      )}
    </Field>
  );
  // Nomor ditulis sebagai teks (inputMode angka) agar nol awal tidak hilang (FR-017).
  const numeric = (
    field: "nik" | "nib" | "phone" | "capital_idr" | "years_operating",
    label: string,
    hint?: string,
    prefix?: string,
  ) => (
    <Field id={field} label={label} required={required.has(field)} error={errors[field]} hint={hint}>
      {prefix ? (
        <div className="input-group">
          <span className="pl-3 text-sm font-semibold text-muted select-none" aria-hidden="true">
            {prefix}
          </span>
          <input
            id={field}
            type="text"
            inputMode={field === "phone" ? "tel" : "numeric"}
            autoComplete="off"
            className="font-mono tabular-nums"
            value={values[field]}
            onChange={(e) => update(field, e.target.value)}
            {...invalid(field)}
          />
        </div>
      ) : (
        <input
          id={field}
          type="text"
          inputMode={field === "phone" ? "tel" : "numeric"}
          autoComplete="off"
          className="font-mono tabular-nums"
          value={values[field]}
          onChange={(e) => update(field, e.target.value)}
          {...invalid(field)}
        />
      )}
    </Field>
  );
  const yesNo = (field: "has_nib" | "has_pirt" | "has_halal", label: string) => (
    <Field id={field} label={label} required={required.has(field)} error={errors[field]}>
      <select
        id={field}
        value={values[field]}
        onChange={(e) => update(field, e.target.value as TriState)}
        {...invalid(field)}
      >
        <option value="">— belum diisi —</option>
        <option value="ya">Ya</option>
        <option value="tidak">Tidak</option>
      </select>
    </Field>
  );
  const checkboxes = (field: "marketing_channels" | "training_history", label: string, items: Option[]) => (
    <fieldset
      id={field}
      tabIndex={-1}
      className={errors[field] ? "field field-invalid scroll-mt-20" : "field scroll-mt-20"}
      {...invalid(field)}
    >
      <legend>
        {label}
        <span className="field-required"> (boleh lebih dari satu{required.has(field) ? ", wajib" : ""})</span>
      </legend>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {items.map((o) => (
          <label
            key={o.code}
            className="checkbox cursor-pointer rounded-[var(--radius-control)] border border-line-soft bg-canvas px-3 py-2 text-sm transition-colors duration-150 hover:border-line hover:bg-surface-low has-[:checked]:border-brand has-[:checked]:bg-brand-soft has-[:checked]:font-semibold has-[:checked]:text-primary"
          >
            <input type="checkbox" checked={values[field].includes(o.code)} onChange={() => toggle(field, o.code)} />
            <span>{o.label}</span>
          </label>
        ))}
      </div>
      {errors[field] ? (
        <p className="field-error" id={`${field}-error`} role="alert">
          {errors[field]}
        </p>
      ) : null}
    </fieldset>
  );
  const group = (title: string, children: ReactNode) => (
    <fieldset className="form-group">
      <legend>{title}</legend>
      {children}
    </fieldset>
  );

  return (
    <form onSubmit={handleSubmit} noValidate className="page">
      <PageHeader
        title={business ? "Ubah data usaha" : "Tambah usaha"}
        back={{ to: backTo, label: business ? "Kembali ke detail usaha" : "Kembali ke daftar usaha" }}
        description={
          <>
            <p className="notice-warning">
              Pilihan daftar berlabel {options.status}. Atribut wajib: {options.required_status}.
            </p>
            <p className="muted">
              Isian bertanda <span className="field-required">(wajib)</span> harus diisi sebelum disimpan.
            </p>
          </>
        }
      />

      {failure ? (
        <div
          className="alert alert-error [&_h2]:mt-0 [&_h2]:mb-1 [&_h2]:text-base [&_ul]:mt-1 [&_ul]:mb-0 [&_ul]:list-disc [&_ul]:pl-5 [&_a]:font-semibold [&_a]:text-danger"
          role="alert"
          tabIndex={-1}
          ref={summaryRef}
        >
          <h2>{failure.message}</h2>
          {Object.keys(errors).length > 0 ? (
            <ul>
              {Object.entries(errors).map(([field, message]) =>
                FIELD_LABELS[field] ? (
                  <li key={field}>
                    <a href={`#${anchorFor(field)}`}>
                      {FIELD_LABELS[field]}: {message}
                    </a>
                  </li>
                ) : (
                  <li key={field}>{message}</li>
                ),
              )}
            </ul>
          ) : null}
          {failure.conflict && business ? (
            <p>
              <Link to={`/umkm/${business.id}`}>Buka data terbaru</Link> (isian di halaman ini belum tersimpan).
            </p>
          ) : null}
          {!failure.conflict && Object.keys(errors).length === 0 ? <p>Isian Anda masih ada di halaman ini.</p> : null}
        </div>
      ) : null}

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-7">
          {group(
            "Wilayah",
            <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
              <Field id="district" label="Kecamatan" required hint="Terkunci pada penugasan Anda.">
                <input id="district" type="text" value={districtLabel} readOnly disabled />
              </Field>
              <Field id="village_code" label="Desa" required error={errors.village_code ?? errors.district_code}>
                <input
                  id="village_code"
                  type="text"
                  value={villageLabel}
                  readOnly
                  disabled
                  aria-invalid={errors.village_code || errors.district_code ? true : undefined}
                  aria-describedby={errors.village_code || errors.district_code ? "village_code-error" : undefined}
                />
              </Field>
            </div>,
          )}

          {group(
            "Identitas pengusaha",
            <>
              {text("owner_name", "Nama pengusaha")}
              <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
                {numeric("nik", "NIK", "16 digit angka.")}
                {numeric("phone", "Nomor telepon", "Angka, boleh diawali +.")}
              </div>
              {text("address", "Alamat", true)}
            </>,
          )}

          {group(
            "Usaha",
            <>
              <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
                {text("business_name", "Nama usaha")}
                {numeric("years_operating", "Lama usaha (tahun)", "Bilangan bulat, mis. 3.")}
              </div>
              {text(
                "business_type_raw",
                "Jenis usaha",
                false,
                "Tulis sesuai keterangan pelaku usaha.",
                "Mis. Warung sembako, tenun ulos, bengkel motor, penjahit",
              )}
              {text("main_product_description", "Deskripsi produk utama", true)}
            </>,
          )}

          {group(
            "Ekonomi",
            <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
              {numeric("capital_idr", "Modal (rupiah penuh, bukan omzet)", "Angka tanpa titik, mis. 2500000. Boleh 0.", "Rp")}
              <Field
                id="annual_sales_band"
                label="Kisaran penjualan tahunan"
                required={required.has("annual_sales_band")}
                error={errors.annual_sales_band}
              >
                <select
                  id="annual_sales_band"
                  value={values.annual_sales_band}
                  onChange={(e) => update("annual_sales_band", e.target.value)}
                  {...invalid("annual_sales_band")}
                >
                  <option value="">— belum diisi —</option>
                  {options.annual_sales_bands.map((o) => (
                    <option key={o.code} value={o.code}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </Field>
            </div>,
          )}

          {group(
            "Legalitas",
            <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
              {yesNo("has_nib", "Memiliki NIB")}
              {numeric("nib", "Nomor NIB", "13 digit angka; boleh dikosongkan.")}
              {yesNo("has_pirt", "Memiliki PIRT")}
              {yesNo("has_halal", "Memiliki sertifikat halal")}
            </div>,
          )}

          {group(
            "Pemasaran dan pembinaan",
            <>
              {checkboxes("marketing_channels", "Saluran pemasaran", options.marketing_channels)}
              {checkboxes("training_history", "Riwayat pelatihan", options.training_history)}
            </>,
          )}

          {group(
            "Status operasional",
            <p className="muted">
              {business
                ? `${STATUS_LABELS[business.operational_status]}. Ubah lewat tombol "Ubah status" di halaman detail.`
                : "Aktif (usaha baru)."}
            </p>,
          )}

          {business
            ? group(
                "Alasan perubahan",
                <Field id="change_reason" label="Alasan perubahan (opsional)" error={errors.change_reason}>
                  <select
                    id="change_reason"
                    value={changeReason}
                    onChange={(e) => {
                      keyRef.current = null;
                      setChangeReason(e.target.value);
                    }}
                    {...invalid("change_reason")}
                  >
                    <option value="">— tanpa alasan —</option>
                    {options.change_reasons.map((o) => (
                      <option key={o.code} value={o.code}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </Field>,
              )
            : null}

          {duplicatePrompt ? (
            <DuplicateWarning
              message={duplicatePrompt.message}
              candidates={duplicatePrompt.candidates}
              submitting={submitting}
              serverError={duplicateError}
              onCancel={() => {
                setDuplicatePrompt(null);
                setDuplicateError(null);
              }}
              onContinue={(explanation) =>
                void submitForm({
                  candidate_ids: duplicatePrompt.candidates.map((c) => c.id),
                  explanation,
                })
              }
            />
          ) : null}
        </div>

        <aside className="flex min-w-0 flex-col gap-4 lg:sticky lg:top-20 lg:col-span-5">
          <Card padding="compact" aria-live="polite">
            <h2 className="mt-0 mb-2 font-headline text-base font-semibold text-ink">
              Pratinjau skala usaha
            </h2>
            <p className="mt-0 mb-2 text-xs text-muted">
              Dihitung oleh server menurut aturan PP 7/2021 (belum disimpan).
            </p>
            <div className="rounded-[var(--radius-control)] border border-line-soft bg-surface-low p-3">
              {scalePreview.status === "ready" ? <ScaleSummary scale={scalePreview.scale} /> : null}
              {scalePreview.status === "loading" || scalePreview.status === "idle" ? (
                <p className="muted m-0 text-sm">Menghitung pratinjau skala…</p>
              ) : null}
              {scalePreview.status === "error" ? (
                <p className="muted m-0 text-sm">
                  Pratinjau skala tidak tersedia saat ini. Data tetap dapat disimpan; skala dihitung saat menyimpan.
                </p>
              ) : null}
            </div>
          </Card>

          <Card padding="compact" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="m-0 font-headline text-base font-semibold text-ink">
                Pengenalan KBLI 2025
              </h2>
              <SimulasiLabel />
            </div>
            <div className="flex items-start gap-3 rounded-[var(--radius-control)] border border-line-soft bg-canvas p-3">
              <div className="flex shrink-0 flex-col items-center justify-center rounded-[var(--radius-control)] bg-primary px-3 py-1.5 text-white">
                <span className="text-[10px] font-semibold tracking-wider opacity-85 uppercase">Kode</span>
                <span className="font-mono text-code-lg font-semibold tabular-nums">—</span>
              </div>
              <div className="min-w-0 flex-1 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted">Skor Konsistensi</span>
                  <span className="font-mono font-semibold text-subtle tabular-nums">— / 5</span>
                </div>
                <p className="mt-1.5 mb-0 leading-relaxed text-muted">
                  Standardisasi otomatis (<code className="font-mono">/api/businesses/&#123;id&#125;/standardizations</code>) diterapkan pada Tahap T5. Anda tetap dapat menyimpan data usaha sekarang.
                </p>
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <button type="button" className="w-full gap-2 text-sm" disabled>
                <IconSparkles className="h-4 w-4" />
                <span>Kenali KBLI Otomatis (Menunggu T5)</span>
              </button>
              <Link className="button-secondary w-full gap-2 text-sm" to="/referensi/kbli" target="_blank" rel="noreferrer">
                <IconMenuBook className="h-4 w-4" />
                <span>Buka Penjelajah KBLI 2025</span>
              </Link>
            </div>
          </Card>

          <Card padding="compact" className="grid gap-3" role="status" aria-live="polite">
            <div>
              <h2 className="mt-0 mb-1 font-headline text-base font-semibold text-ink">
                Penyimpanan &amp; draf
              </h2>
              <p className="muted m-0 text-xs leading-relaxed">
                {!draft.online
                  ? "Koneksi terputus — simpan draf dijeda; isian tetap di halaman ini."
                  : draft.saving
                    ? "Menyimpan draf…"
                    : draft.savedAt
                      ? `Draf tersimpan pada ${formatWib(draft.savedAt)} (revisi ${draft.draftRevision ?? 1}).`
                      : "Draf belum disimpan."}
              </p>
            </div>
            {draft.error ? (
              <p className="field-error" role="alert">
                {draft.error}{" "}
                {draft.conflict ? <Link to="/draf">Buka daftar draf</Link> : null}
              </p>
            ) : null}
            {draft.warnings.length > 0 ? (
              <div className="notice-warning [&_ul]:mt-1 [&_ul]:mb-0 [&_ul]:list-disc [&_ul]:pl-5">
                <strong>Peringatan draf (tidak menghalangi simpan draf):</strong>
                <ul>
                  {draft.warnings.map((w) => (
                    <li key={w.field}>
                      {FIELD_LABELS[w.field] ?? w.field}: {w.message}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <div className="flex flex-col gap-2 border-t border-line-soft pt-3">
              <button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Menyimpan…" : "Simpan data"}
              </button>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  className="button-secondary text-sm"
                  disabled={!draft.online || draft.saving || draft.conflict || submitting}
                  onClick={() => {
                    void draft.saveDraft().then((ok) => {
                      if (ok) showToast("Draf berhasil disimpan.", "success");
                    });
                  }}
                >
                  {draft.saving ? "Menyimpan…" : "Simpan draf"}
                </button>
                <Link className="button-secondary text-sm" to={backTo}>
                  Batal
                </Link>
              </div>
            </div>
          </Card>
        </aside>
      </div>
    </form>
  );
}
