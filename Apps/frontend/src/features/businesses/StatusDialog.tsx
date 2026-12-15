// Ubah status operasional dengan alasan wajib dari daftar tertutup (FR-025, US3, T063).
// Tanpa isian bebas; mengirim revisi yang sedang dilihat dan satu Idempotency-Key per tindakan.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useToast } from "../../app/ToastProvider";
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
  const { showToast } = useToast();
  const [status, setStatus] = useState<OperationalStatus | "">("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  // Fokus ke judul panel saat dibuka agar pengguna papan ketik/pembaca layar langsung berada di sini.
  useEffect(() => headingRef.current?.focus(), []);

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
        const msg = "Terjadi kesalahan yang tidak terduga. Coba lagi.";
        setMessage(msg);
        showToast(msg, "error", "Status belum tersimpan.");
      } else {
        if (error.kind === "UNAUTHENTICATED") onUnauthenticated();
        setErrors(Object.fromEntries(error.fields.map((f) => [f.field, f.message])));
        setMessage(error.message);
        showToast(error.message, "error", "Status belum tersimpan.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      className="card mb-4 border-l-[5px] border-l-brand p-5"
      onSubmit={handleSubmit}
      aria-labelledby="status-dialog-title"
      noValidate
    >
      <h2 id="status-dialog-title" ref={headingRef} tabIndex={-1} className="mt-0 mb-1 focus-visible:outline-offset-4">
        Ubah status operasional
      </h2>
      <p className="mt-0 mb-4 text-muted">
        Status sekarang: <strong>{STATUS_LABELS[business.operational_status]}</strong> (revisi {business.revision})
      </p>
      {message ? (
        <div className="alert alert-error" role="alert">
          <strong>Status belum tersimpan.</strong> {message}
        </div>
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
      <div className="mt-4 flex flex-wrap gap-2 border-t border-line-soft pt-4">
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
