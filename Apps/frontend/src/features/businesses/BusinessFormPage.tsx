// Formulir tambah/ubah usaha (FR-009–FR-017, FR-006, US2, T062). Rute /umkm/baru dan
// /umkm/:id/ubah. Kecamatan/desa terkunci pada penugasan operator. Pesan klien dan `fields[]`
// server tampil di dekat isian; isian tetap di halaman saat gagal. Satu Idempotency-Key per
// tindakan simpan, dipakai ulang saat diulang tanpa perubahan isi (research R8).
// Isian hanya disimpan di state React (tanpa penyimpanan perangkat, FR-032).
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Field } from "../../components/Field";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { newRequestKey } from "../../lib/format";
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
import { STATUS_LABELS, type BusinessDetail, type FormOptions, type Option } from "./types";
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

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; values: FormValues; business: BusinessDetail | null };

export function BusinessFormPage() {
  const { id } = useParams();
  const isEdit = id !== undefined;
  const navigate = useNavigate();
  const { state: auth } = useAuth();
  const user = auth.status === "ready" ? auth.user : null;
  const formOptions = useFormOptions();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    if (!isEdit) {
      setLoad({
        status: "ready",
        business: null,
        values: {
          ...emptyFormValues(),
          district_code: user?.village?.district_code ?? "",
          village_code: user?.village?.code ?? "",
        },
      });
      return;
    }
    setLoad({ status: "loading" });
    apiRequest<BusinessDetail>(`/api/businesses/${id}`)
      .then((business) => setLoad({ status: "ready", business, values: valuesFromDetail(business) }))
      .catch((error: unknown) =>
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat data." }),
      );
  }, [id, isEdit, user]);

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
      key={load.business?.revision ?? "baru"}
      initial={load.values}
      business={load.business}
      options={formOptions.options}
      villageLabel={load.business ? load.business.village_name : user.village.name}
      districtLabel={load.business ? load.business.district_name : user.village.district_name}
      onSaved={(saved, notice) => navigate(`/umkm/${saved.id}`, { state: { notice } })}
    />
  );
}

interface BusinessFormProps {
  initial: FormValues;
  business: BusinessDetail | null;
  options: FormOptions;
  villageLabel: string;
  districtLabel: string;
  onSaved: (business: BusinessDetail, notice: string) => void;
}

function BusinessForm({ initial, business, options, villageLabel, districtLabel, onSaved }: BusinessFormProps) {
  const [values, setValues] = useState<FormValues>(initial);
  const [changeReason, setChangeReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<{ message: string; conflict: boolean } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);
  const summaryRef = useRef<HTMLDivElement>(null);
  const required = new Set(options.required_submit_fields);
  const backTo = business ? `/umkm/${business.id}` : "/umkm";

  // Setelah simpan gagal, fokus pindah ke ringkasan galat di atas formulir.
  useEffect(() => {
    if (failure) summaryRef.current?.focus();
  }, [failure]);

  // Hubungkan isian yang salah dengan pesannya untuk pembaca layar.
  const invalid = (field: string) =>
    errors[field] ? { "aria-invalid": true as const, "aria-describedby": `${field}-error` } : {};

  function update<K extends FieldName>(field: K, value: FormValues[K]) {
    keyRef.current = null; // isi berubah: tindakan simpan baru dengan kunci baru
    setValues((current) => ({ ...current, [field]: value }));
  }

  function toggle(field: "marketing_channels" | "training_history", code: string) {
    const current = values[field];
    update(field, current.includes(code) ? current.filter((c) => c !== code) : [...current, code]);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setFailure(null);
    const found = validateForm(values, {
      requiredFields: options.required_submit_fields,
      annualSalesBands: options.annual_sales_bands.map((o) => o.code),
      marketingChannels: options.marketing_channels.map((o) => o.code),
      trainingHistory: options.training_history.map((o) => o.code),
    });
    setErrors(found as Record<string, string>);
    if (Object.keys(found).length > 0) {
      setFailure({ message: "Periksa kembali isian yang ditandai.", conflict: false });
      return;
    }

    keyRef.current ??= newRequestKey();
    setSubmitting(true);
    try {
      const body: Record<string, unknown> = { ...toPayload(values) };
      if (business) {
        body.revision = business.revision;
        if (changeReason) body.change_reason = changeReason;
      }
      const saved = await apiRequest<BusinessDetail>(business ? `/api/businesses/${business.id}` : "/api/businesses", {
        method: business ? "PUT" : "POST",
        body,
        idempotencyKey: keyRef.current,
      });
      keyRef.current = null;
      onSaved(saved, business ? `Perubahan tersimpan (revisi ${saved.revision}).` : "Data usaha tersimpan (revisi 1).");
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(Object.fromEntries(error.fields.map((f) => [f.field, f.message])));
        setFailure({ message: error.message, conflict: error.kind === "REVISION_CONFLICT" });
      } else {
        setFailure({ message: "Terjadi kesalahan yang tidak terduga. Coba lagi.", conflict: false });
      }
    } finally {
      setSubmitting(false);
    }
  }

  const text = (field: keyof typeof TEXT_LIMITS, label: string, multiline = false, hint?: string) => (
    <Field id={field} label={label} required={required.has(field)} error={errors[field]} hint={hint}>
      {multiline ? (
        <textarea
          id={field}
          rows={3}
          value={values[field]}
          onChange={(e) => update(field, e.target.value)}
          {...invalid(field)}
        />
      ) : (
        <input
          id={field}
          type="text"
          value={values[field]}
          onChange={(e) => update(field, e.target.value)}
          {...invalid(field)}
        />
      )}
    </Field>
  );
  // Nomor ditulis sebagai teks (inputMode angka) agar nol awal tidak hilang (FR-017).
  const numeric = (field: "nik" | "nib" | "phone" | "capital_idr" | "years_operating", label: string, hint?: string) => (
    <Field id={field} label={label} required={required.has(field)} error={errors[field]} hint={hint}>
      <input
        id={field}
        type="text"
        inputMode={field === "phone" ? "tel" : "numeric"}
        autoComplete="off"
        value={values[field]}
        onChange={(e) => update(field, e.target.value)}
        {...invalid(field)}
      />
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
      className={errors[field] ? "field field-invalid" : "field"}
      {...invalid(field)}
    >
      <legend>
        {label}
        <span className="field-required"> (boleh lebih dari satu{required.has(field) ? ", wajib" : ""})</span>
      </legend>
      <div className="checkbox-group">
        {items.map((o) => (
          <label key={o.code} className="checkbox">
            <input type="checkbox" checked={values[field].includes(o.code)} onChange={() => toggle(field, o.code)} />
            {o.label}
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
    <form onSubmit={handleSubmit} noValidate className="business-form page-narrow">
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
        <div className="alert alert-error error-summary" role="alert" tabIndex={-1} ref={summaryRef}>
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

      {group(
        "Wilayah",
        <>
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
        </>,
      )}

      {group(
        "Identitas pengusaha",
        <>
          {text("owner_name", "Nama pengusaha")}
          {numeric("nik", "NIK", "16 digit angka.")}
          {numeric("phone", "Nomor telepon", "Angka, boleh diawali +.")}
          {text("address", "Alamat", true)}
        </>,
      )}

      {group(
        "Usaha",
        <>
          {text("business_name", "Nama usaha")}
          {text("business_type_raw", "Jenis usaha", false, "Tulis sesuai keterangan pelaku usaha.")}
          {text("main_product_description", "Deskripsi produk utama", true)}
          {numeric("years_operating", "Lama usaha (tahun)", "Bilangan bulat, mis. 3.")}
        </>,
      )}

      {group(
        "Ekonomi",
        <>
          {numeric("capital_idr", "Modal (rupiah penuh, bukan omzet)", "Angka tanpa titik, mis. 2500000. Boleh 0.")}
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
        </>,
      )}

      {group(
        "Legalitas",
        <>
          {yesNo("has_nib", "Memiliki NIB")}
          {numeric("nib", "Nomor NIB", "13 digit angka; boleh dikosongkan.")}
          {yesNo("has_pirt", "Memiliki PIRT")}
          {yesNo("has_halal", "Memiliki sertifikat halal")}
        </>,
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

      {business ? (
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
        </Field>
      ) : null}

      <div className="actions form-actions">
        <button type="submit" disabled={submitting}>
          {submitting ? "Menyimpan…" : "Simpan data"}
        </button>
        <Link className="button-secondary" to={backTo}>
          Batal
        </Link>
      </div>
    </form>
  );
}
