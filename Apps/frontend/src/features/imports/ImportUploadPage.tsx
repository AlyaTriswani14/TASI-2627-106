// Unggah berkas .xlsx (T047; contracts 002 §3.1 POST /api/imports). Batas 10 MB diperiksa di klien
// sebelum kirim; server tetap memeriksa ulang. Satu Idempotency-Key per percobaan unggah: kunci
// dipakai ulang bila percobaan yang sama diulang setelah gangguan jaringan, dan dibuat baru saat
// berkas diganti.
import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { IconUploadFile } from "../../components/NavIcons";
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
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const keyRef = useRef<string | null>(null);

  function chooseFile(next: File | null) {
    keyRef.current = null;
    setError(null);
    setFile(next);
    if (next && isTooLarge(next.size)) setError("Ukuran berkas melebihi 10 MB.");
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0] ?? null;
    if (dropped) chooseFile(dropped);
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
    <section className="mx-auto max-w-[760px]">
      <PageHeader
        title="Unggah berkas impor"
        back={{ to: "/impor", label: "Kembali ke daftar impor" }}
        description="Berkas Excel .xlsx, paling besar 10 MB dan 5.000 baris per sheet. Berkas asli disimpan utuh sebagai sumber."
      />
      <form className="card px-5 py-5" onSubmit={handleSubmit} noValidate>
        <div className={`field${error ? " field-invalid" : ""}`}>
          <label htmlFor="berkas-impor">Berkas .xlsx</label>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            className={`mt-1 flex flex-col items-center gap-2 rounded-[var(--radius-card)] border border-dashed p-5 text-center transition-colors duration-150 ${
              dragging
                ? "border-brand bg-brand-soft"
                : "border-line bg-surface-low"
            }`}
          >
            <IconUploadFile className="h-8 w-8 text-primary" />
            <p className="m-0 text-sm font-medium text-ink">
              Pilih atau letakkan berkas lembar kerja Excel (<code className="font-mono">.xlsx</code>)
            </p>
            <input
              id="berkas-impor"
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              aria-describedby={error ? "berkas-impor-galat" : "berkas-impor-hint"}
              onChange={(e) => chooseFile(e.target.files?.[0] ?? null)}
            />
            <p id="berkas-impor-hint" className="field-hint">
              Wilayah dan kolom dipetakan per sheet pada langkah pratinjau berikutnya.
            </p>
          </div>
          {file ? (
            <p className="field-hint mt-2 font-medium text-ink">
              Berkas terpilih: {file.name} · {formatFileSize(file.size)}
            </p>
          ) : null}
          {error ? (
            <p className="field-error" id="berkas-impor-galat" role="alert">
              {error}
            </p>
          ) : null}
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line-soft pt-4">
          <span className="text-xs text-muted">Snapshot asli disimpan tanpa diubah.</span>
          <button type="submit" disabled={submitting || !file || isTooLarge(file.size)}>
            {submitting ? "Mengunggah…" : "Unggah"}
          </button>
        </div>
      </form>
    </section>
  );
}
