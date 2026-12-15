// Penandaan pasangan duplikat oleh staf (T075; contracts 002 §3.3 POST /markings).
// Status dan alasan dari daftar tertutup (data-model §8); mengirim expected_version yang sedang
// dilihat. Penandaan tidak menggabungkan atau menghapus usaha.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Field } from "../../components/Field";
import { ApiError, apiRequest } from "../../lib/api";
import { newRequestKey } from "../../lib/format";
import { MARKING_STATUSES, reasonsForStatus, STAFF_STATUS_LABELS } from "./duplicateFormat";
import type { DuplicatePairDetail, MarkingStatus } from "./types";

interface MarkingDialogProps {
  pair: DuplicatePairDetail;
  onMarked: (pair: DuplicatePairDetail) => void;
  onConflict: () => void;
  onClose: () => void;
  onUnauthenticated: () => void;
}

export function MarkingDialog({ pair, onMarked, onConflict, onClose, onUnauthenticated }: MarkingDialogProps) {
  const [status, setStatus] = useState<MarkingStatus | "">("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => headingRef.current?.focus(), []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!status) found.status = "Pilih penilaian.";
    if (!reason) found.reason = "Pilih alasan dari daftar.";
    setErrors(found);
    setMessage(null);
    setConflict(false);
    if (Object.keys(found).length > 0) return;

    keyRef.current ??= newRequestKey();
    setSubmitting(true);
    try {
      const updated = await apiRequest<DuplicatePairDetail>(`/api/duplicate-pairs/${pair.id}/markings`, {
        method: "POST",
        body: { status, reason, expected_version: pair.staff_status_version },
        idempotencyKey: keyRef.current,
      });
      keyRef.current = null;
      onMarked(updated);
    } catch (error) {
      if (!(error instanceof ApiError)) {
        setMessage("Terjadi kesalahan yang tidak terduga. Coba lagi.");
      } else if (error.kind === "UNAUTHENTICATED") {
        onUnauthenticated();
      } else if (error.kind === "REVISION_CONFLICT") {
        keyRef.current = null;
        setConflict(true);
      } else {
        setErrors(Object.fromEntries(error.fields.map((f) => [f.field, f.message])));
        setMessage(error.message);
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      className="card mb-4 border-l-[5px] border-l-brand p-5"
      onSubmit={handleSubmit}
      aria-labelledby="marking-dialog-title"
      noValidate
    >
      <h2 id="marking-dialog-title" ref={headingRef} tabIndex={-1} className="mt-0 mb-1 focus-visible:outline-offset-4">
        Tandai pasangan
      </h2>
      <p className="mt-0 mb-4 text-muted">
        Status sekarang: <strong>{STAFF_STATUS_LABELS[pair.staff_status]}</strong> (versi {pair.staff_status_version})
      </p>
      {conflict ? (
        <div className="alert alert-error" role="alert">
          <strong>Penandaan belum tersimpan.</strong> Staf lain sudah menandai pasangan ini lebih dulu. Muat ulang untuk
          melihat penandaan terbaru, lalu tandai lagi bila perlu.{" "}
          <button type="button" className="button-secondary" onClick={onConflict}>
            Muat ulang
          </button>
        </div>
      ) : null}
      {message ? (
        <div className="alert alert-error" role="alert">
          <strong>Penandaan belum tersimpan.</strong> {message}
        </div>
      ) : null}
      <Field id="marking-status" label="Penilaian" required error={errors.status}>
        <select
          id="marking-status"
          value={status}
          onChange={(e) => {
            keyRef.current = null;
            setStatus(e.target.value as MarkingStatus | "");
            setReason("");
          }}
        >
          <option value="">— pilih penilaian —</option>
          {MARKING_STATUSES.map((s) => (
            <option key={s} value={s}>
              {STAFF_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
      </Field>
      <Field id="marking-reason" label="Alasan" required error={errors.reason}>
        <select
          id="marking-reason"
          value={reason}
          disabled={!status}
          onChange={(e) => {
            keyRef.current = null;
            setReason(e.target.value);
          }}
        >
          <option value="">— pilih alasan —</option>
          {status
            ? reasonsForStatus(status).map((r) => (
                <option key={r.code} value={r.code}>
                  {r.label}
                </option>
              ))
            : null}
        </select>
      </Field>
      <div className="mt-4 flex flex-wrap gap-2 border-t border-line-soft pt-4">
        <button type="submit" disabled={submitting}>
          {submitting ? "Menyimpan…" : "Simpan penandaan"}
        </button>
        <button type="button" className="button-secondary" onClick={onClose} disabled={submitting}>
          Batal
        </button>
      </div>
    </form>
  );
}
