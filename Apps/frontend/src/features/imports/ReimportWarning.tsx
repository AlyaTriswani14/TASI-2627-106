// Peringatan impor ulang (T059; FR-015, SC-005, contracts 002 §1 REIMPORT_CONFIRMATION_REQUIRED).
// Menampilkan tanggal, pengimpor, dan jumlah usaha batch sebelumnya. Staf memilih "batalkan" (batch
// ini dibatalkan) atau "lanjutkan" dengan alasan dari daftar tertutup (wajib).
import { useState } from "react";
import { REIMPORT_REASON_LABELS, REIMPORT_REASONS, reimportWarningText, type ReimportReason } from "./importFormat";
import type { PreviousBatch } from "./types";

interface ReimportWarningProps {
  previous: PreviousBatch;
  busy: boolean;
  onContinue: (reason: ReimportReason) => void;
  onCancelBatch: () => void;
}

export function ReimportWarning({ previous, busy, onContinue, onCancelBatch }: ReimportWarningProps) {
  const [reason, setReason] = useState<ReimportReason | "">("");
  const [missing, setMissing] = useState(false);

  function submit() {
    if (!reason) {
      setMissing(true);
      return;
    }
    onContinue(reason);
  }

  return (
    <div className="notice-warning mb-3 space-y-2 p-4" role="alert" aria-labelledby="judul-impor-ulang">
      <h3 id="judul-impor-ulang" className="mt-0 mb-1.5 text-base font-bold">
        Berkas ini sudah pernah diimpor
      </h3>
      <p>{reimportWarningText(previous)}</p>
      <p>Mengimpor ulang dapat menggandakan usaha. Lanjutkan hanya dengan alasan yang jelas.</p>
      <fieldset className="field my-3 border-0 p-0" aria-invalid={missing}>
        <legend>Alasan melanjutkan impor ulang</legend>
        {REIMPORT_REASONS.map((value) => (
          <label key={value} className="checkbox">
            <input
              type="radio"
              name="alasan-impor-ulang"
              value={value}
              checked={reason === value}
              onChange={() => {
                setReason(value);
                setMissing(false);
              }}
            />
            {REIMPORT_REASON_LABELS[value]}
          </label>
        ))}
        {missing ? <p className="field-error">Pilih alasan sebelum melanjutkan.</p> : null}
      </fieldset>
      <div className="mt-3 flex flex-wrap gap-2 border-t border-warning-border/60 pt-3">
        <button type="button" onClick={submit} disabled={busy}>
          Lanjutkan impor ulang
        </button>
        <button type="button" className="button-secondary" onClick={onCancelBatch} disabled={busy}>
          Batalkan impor ini
        </button>
      </div>
    </div>
  );
}
