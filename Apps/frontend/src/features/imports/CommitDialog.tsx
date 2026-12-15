// Konfirmasi impor (T050; contracts 002 §3.1 POST commit). Satu Idempotency-Key per percobaan:
// kunci dibuat saat dialog dibuka dan dipakai ulang bila pengiriman diulang setelah gangguan jaringan.
// Tombol nonaktif selama terkirim. ROWS_UNRESOLVED menampilkan nomor baris yang belum selesai.
import { useRef, useState } from "react";
import { ModalDialog } from "../../components/ModalDialog";
import { ApiError, apiRequest } from "../../lib/api";
import { newRequestKey } from "../../lib/format";
import { parsePreviousBatch } from "./importFormat";
import type { BatchSummary, ImportBatch, PreviousBatch } from "./types";

interface CommitDialogProps {
  batchId: string;
  summary: Partial<BatchSummary>;
  onCommitted: (batch: ImportBatch) => void;
  onClose: () => void;
  onUnauthenticated: () => void;
  /** 409 impor ulang saat konfirmasi (R19): halaman menampilkan peringatan dan meminta alasan. */
  onReimportRequired: (previous: PreviousBatch) => void;
}

export function CommitDialog({
  batchId,
  summary,
  onCommitted,
  onClose,
  onUnauthenticated,
  onReimportRequired,
}: CommitDialogProps) {
  const keyRef = useRef(newRequestKey());
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rowNumbers, setRowNumbers] = useState<number[]>([]);
  const [total, setTotal] = useState(0);
  const [duplicateBlocked, setDuplicateBlocked] = useState(false);

  const toImport = (summary.valid ?? 0) + (summary.valid_with_findings ?? 0);

  async function confirm() {
    setSubmitting(true);
    setError(null);
    setRowNumbers([]);
    try {
      const batch = await apiRequest<ImportBatch>(`/api/imports/${batchId}/commit`, {
        method: "POST",
        body: {},
        idempotencyKey: keyRef.current,
      });
      onCommitted(batch);
    } catch (err) {
      if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") return onUnauthenticated();
      if (err instanceof ApiError && err.kind === "REIMPORT_CONFIRMATION_REQUIRED") {
        const previous = parsePreviousBatch(err.details.previous_batch);
        if (previous) return onReimportRequired(previous);
      }
      if (err instanceof ApiError && (err.kind === "ROWS_UNRESOLVED" || err.kind === "DUPLICATE_REVIEW_REQUIRED")) {
        setDuplicateBlocked(err.kind === "DUPLICATE_REVIEW_REQUIRED");
        setRowNumbers(err.details.row_numbers ?? []);
        setTotal(err.details.total ?? 0);
      }
      if (!(err instanceof ApiError) || (err.kind !== "NETWORK" && err.kind !== "SERVICE_UNAVAILABLE")) {
        keyRef.current = newRequestKey();
      }
      setError(err instanceof ApiError ? err.message : "Konfirmasi gagal.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ModalDialog
      labelledBy="judul-konfirmasi"
      onClose={onClose}
      closeDisabled={submitting}
      initialFocusRef={headingRef}
      maxWidthClass="max-w-[36rem]"
      className="border-l-[5px] border-l-brand"
    >
      <h2 id="judul-konfirmasi" ref={headingRef} tabIndex={-1} className="mt-0 focus-visible:outline-offset-4">
        Konfirmasi impor
      </h2>
      <p>
        {toImport} baris akan dibuat sebagai usaha baru; {summary.excluded ?? 0} baris dikecualikan. Usaha hasil impor
        belum berstatus terverifikasi sampai operator desa menyimpan formulirnya. Tindakan ini tidak dapat dibatalkan.
      </p>
      {error ? (
        <div className="alert alert-error" role="alert">
          <p>{error}</p>
          {rowNumbers.length > 0 ? (
            <p>
              Baris: {rowNumbers.join(", ")}
              {total > rowNumbers.length ? ` dan ${total - rowNumbers.length} lainnya` : ""}.
            </p>
          ) : null}
          {duplicateBlocked ? (
            <p>
              Ada usaha baru yang terdata setelah pratinjau dibangun dan cocok dengan baris di atas. Tutup dialog, buka
              "Ubah sheet atau pemetaan", lalu bangun ulang pratinjau untuk meninjau kandidat itu.
            </p>
          ) : null}
        </div>
      ) : null}
      <div className="mt-4 flex flex-wrap gap-2 border-t border-line-soft pt-4">
        <button type="button" onClick={confirm} disabled={submitting}>
          {submitting ? "Mengonfirmasi…" : "Konfirmasi impor"}
        </button>
        <button type="button" className="button-secondary" onClick={onClose} disabled={submitting}>
          Batal
        </button>
      </div>
    </ModalDialog>
  );
}
