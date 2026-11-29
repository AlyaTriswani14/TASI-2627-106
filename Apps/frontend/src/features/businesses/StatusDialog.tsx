// Ubah status operasional dengan alasan wajib dari daftar tertutup (FR-025, US3, T063).
// Tanpa isian bebas; mengirim revisi yang sedang dilihat dan satu Idempotency-Key per tindakan.
import { useRef, useState, type FormEvent } from "react";
import { Field } from "../../components/Field";
import { ApiError, apiRequest } from "../../lib/api";
import { newRequestKey } from "../../lib/format";
import { STATUS_LABELS, type BusinessDetail, type FormOptions, type OperationalStatus } from "./types";

interface StatusDialogProps {
  business: BusinessDetail;
  options: FormOptions;
  onChanged: (business: BusinessDetail) => void;
  onClose: () => void;
  onUnauthenticated: () => void;
}

export function StatusDialog({ business, options, onChanged, onClose, onUnauthenticated }: StatusDialogProps) {
  const [status, setStatus] = useState<OperationalStatus | "">("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);

  function change<T>(setter: (value: T) => void, value: T) {
    keyRef.current = null; // isi berubah: tindakan simpan baru
    setter(value);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!status) found.operational_status = "Pilih status baru.";
    else if (status === business.operational_status) found.operational_status = "Status baru sama dengan status sekarang.";
    if (!reason) found.reason = "Pilih alasan perubahan status dari daftar.";
    setErrors(found);
    setMessage(null);
    if (Object.keys(found).length > 0) return;

    keyRef.current ??= newRequestKey();
    setSubmitting(true);
    try {
      const updated = await apiRequest<BusinessDetail>(`/api/businesses/${business.id}/status`, {
        method: "POST",
        body: { operational_status: status, reason, revision: business.revision },
        idempotencyKey: keyRef.current,
      });
      keyRef.current = null;
      onChanged(updated);
    } catch (error) {
      if (!(error instanceof ApiError)) {
        setMessage("Terjadi kesalahan yang tidak terduga. Coba lagi.");
      } else {
        if (error.kind === "UNAUTHENTICATED") onUnauthenticated();
        setErrors(Object.fromEntries(error.fields.map((f) => [f.field, f.message])));
        setMessage(error.message);
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="panel" onSubmit={handleSubmit} aria-labelledby="status-dialog-title">
      <h2 id="status-dialog-title">Ubah status operasional</h2>
      <p className="muted">
        Status sekarang: <strong>{STATUS_LABELS[business.operational_status]}</strong> (revisi {business.revision})
      </p>
      {message ? (
        <p className="form-error" role="alert">
          {message}
        </p>
      ) : null}
      <Field id="status-new" label="Status baru" required error={errors.operational_status}>
        <select
          id="status-new"
          value={status}
          onChange={(e) => change(setStatus, e.target.value as OperationalStatus | "")}
        >
          <option value="">— pilih status —</option>
          {options.operational_statuses.map((o) => (
            <option key={o.code} value={o.code} disabled={o.code === business.operational_status}>
              {o.label}
            </option>
          ))}
        </select>
      </Field>
      <Field id="status-reason" label="Alasan perubahan status" required error={errors.reason}>
        <select id="status-reason" value={reason} onChange={(e) => change(setReason, e.target.value)}>
          <option value="">— pilih alasan —</option>
          {options.status_change_reasons.map((o) => (
            <option key={o.code} value={o.code}>
              {o.label}
            </option>
          ))}
        </select>
      </Field>
      <div className="actions">
        <button type="submit" disabled={submitting}>
          {submitting ? "Menyimpan…" : "Simpan status"}
        </button>
        <button type="button" className="button-secondary" onClick={onClose} disabled={submitting}>
          Batal
        </button>
      </div>
    </form>
  );
}
