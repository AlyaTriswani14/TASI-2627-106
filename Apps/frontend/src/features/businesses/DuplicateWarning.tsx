// Peringatan duplikat dalam desa (FR-018–FR-020, US2, T076).
// Tidak merender NIK kandidat; tombol Batal mempertahankan seluruh isian formulir, tombol Lanjut
// mewajibkan penjelasan singkat dengan peringatan larangan menulis NIK/telepon.
import { useEffect, useRef, useState } from "react";
import { Field } from "../../components/Field";
import { formatMatchReasons, type DuplicateCandidate } from "./types";

interface DuplicateWarningProps {
  message: string;
  candidates: DuplicateCandidate[];
  submitting: boolean;
  serverError: string | null;
  onCancel: () => void;
  onContinue: (explanation: string) => void;
}

export function DuplicateWarning({
  message,
  candidates,
  submitting,
  serverError,
  onCancel,
  onContinue,
}: DuplicateWarningProps) {
  const [explanation, setExplanation] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, [candidates]);

  const errorText = localError ?? serverError;

  function handleContinue() {
    const trimmed = explanation.trim();
    if (!trimmed) {
      setLocalError("Penjelasan wajib diisi sebelum melanjutkan.");
      inputRef.current?.focus();
      return;
    }
    setLocalError(null);
    onContinue(trimmed);
  }

  return (
    <div className="card panel duplicate-panel" role="region" aria-labelledby="duplicate-heading">
      <h2 id="duplicate-heading" tabIndex={-1} ref={headingRef}>
        Kemungkinan usaha duplikat di desa ini
      </h2>
      <p>{message}</p>

      <ul className="duplicate-candidates">
        {candidates.map((c) => (
          <li key={c.id} className="duplicate-candidate">
            <div className="duplicate-candidate-top">
              <strong>{c.business_name ?? "(tanpa nama usaha)"}</strong>
              <span className="simulasi-label">{formatMatchReasons(c.match_reasons)}</span>
            </div>
            <div className="muted duplicate-candidate-meta">
              <span>Pengusaha: {c.owner_name ?? "—"}</span>
              <span>Jenis usaha: {c.business_type_raw ?? "—"}</span>
            </div>
          </li>
        ))}
      </ul>

      <p className="notice-warning">
        Peringatan privasi: jangan menulis NIK atau nomor telepon pada penjelasan.
      </p>

      <Field
        id="duplicate-explanation"
        label="Penjelasan mengapa usaha ini tetap disimpan"
        required
        error={errorText ?? undefined}
      >
        <textarea
          ref={inputRef}
          id="duplicate-explanation"
          rows={3}
          maxLength={500}
          placeholder="Mis. Usaha terpisah dengan kegiatan dan lokasi berbeda (jangan tulis NIK/telepon)."
          value={explanation}
          onChange={(e) => {
            setExplanation(e.target.value);
            if (localError) setLocalError(null);
          }}
          aria-invalid={errorText ? true : undefined}
          aria-describedby={errorText ? "duplicate-explanation-error" : undefined}
        />
      </Field>

      <div className="actions">
        <button type="button" onClick={handleContinue} disabled={submitting}>
          {submitting ? "Menyimpan…" : "Lanjut"}
        </button>
        <button type="button" className="button-secondary" onClick={onCancel} disabled={submitting}>
          Batal
        </button>
      </div>
    </div>
  );
}
