// Unggah berkas .xlsx (T047; contracts 002 §3.1 POST /api/imports). Batas 10 MB diperiksa di klien
// sebelum kirim; server tetap memeriksa ulang. Satu Idempotency-Key per percobaan unggah: kunci
// dipakai ulang bila percobaan yang sama diulang setelah gangguan jaringan, dan dibuat baru saat
// berkas diganti.
import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { PageHeader } from "../../components/PageHeader";
import { ApiError, apiUpload } from "../../lib/api";
import { newRequestKey } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { formatFileSize, isTooLarge, rejectReasonLabel } from "./importFormat";
import type { ImportBatch } from "./types";

export function ImportUploadPage() {
  const navigate = useNavigate();
  const { onUnauthenticated } = useAuth();
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);

  function chooseFile(next: File | null) {
    keyRef.current = null;
    setError(null);
    setFile(next);
    if (next && isTooLarge(next.size)) setError("Ukuran berkas melebihi 10 MB.");
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!file) return setError("Pilih berkas .xlsx terlebih dahulu.");
    if (isTooLarge(file.size)) return setError("Ukuran berkas melebihi 10 MB.");
    keyRef.current ??= newRequestKey();
    setSubmitting(true);
    setError(null);
    try {
      const batch = await apiUpload<ImportBatch>("/api/imports", file, file.name, keyRef.current);
      navigate(`/impor/${batch.id}`);
    } catch (err) {
      if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") return onUnauthenticated();
      if (err instanceof ApiError && err.kind === "FILE_REJECTED") {
        keyRef.current = null;
        setError(`Berkas tidak dapat diimpor. ${rejectReasonLabel(err.details.reason)}`);
      } else {
        if (err instanceof ApiError && err.kind !== "NETWORK" && err.kind !== "SERVICE_UNAVAILABLE") {
          keyRef.current = null;
        }
        setError(err instanceof ApiError ? err.message : "Gagal mengunggah berkas.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="page-narrow">
      <PageHeader
        title="Unggah berkas impor"
        back={{ to: "/impor", label: "Kembali ke daftar impor" }}
        description="Berkas Excel .xlsx, paling besar 10 MB dan 5.000 baris per sheet. Berkas asli disimpan utuh sebagai sumber."
      />
      <form className="card" onSubmit={handleSubmit} noValidate>
        <div className={`field${error ? " field-invalid" : ""}`}>
          <label htmlFor="berkas-impor">Berkas .xlsx</label>
          <input
            id="berkas-impor"
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            aria-describedby={error ? "berkas-impor-galat" : undefined}
            onChange={(e) => chooseFile(e.target.files?.[0] ?? null)}
          />
          {file ? (
            <p className="field-hint">
              {file.name} · {formatFileSize(file.size)}
            </p>
          ) : null}
          {error ? (
            <p className="field-error" id="berkas-impor-galat" role="alert">
              {error}
            </p>
          ) : null}
        </div>
        <div className="form-actions">
          <button type="submit" disabled={submitting || !file || isTooLarge(file.size)}>
            {submitting ? "Mengunggah…" : "Unggah"}
          </button>
        </div>
      </form>
    </section>
  );
}
