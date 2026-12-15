// Pilih sheet, baris header, dan pemetaan kolom ke atribut acuan (T048; FR-002–FR-004).
// Usulan pemetaan dari server dapat diubah, dihapus, atau ditambah. Kolom yang juga cocok dengan
// atribut yang sudah diusulkan ditandai agar staf memilih sendiri.
// Fase 4 (T059): berkas + sheet yang pernah dikonfirmasi memunculkan peringatan impor ulang; pratinjau
// baru dibangun setelah staf memilih alasan, atau batch dibatalkan.
import { useState, type FormEvent } from "react";
import { ApiError, apiRequest } from "../../lib/api";
import { ATTRIBUTE_KEYS, ATTRIBUTE_LABELS, parsePreviousBatch, type ReimportReason } from "./importFormat";
import { ReimportWarning } from "./ReimportWarning";
import type { AttributeKey, HeaderInfo, ImportBatch, Mapping, PreviewOut, PreviousBatch } from "./types";

interface ImportSetupStepProps {
  batch: ImportBatch;
  onBuilt: (preview: PreviewOut) => void;
  onUnauthenticated: () => void;
  onCancelBatch: () => void;
  /** Batch terdahulu dari 409 saat konfirmasi; peringatan langsung ditampilkan. */
  initialReimport?: PreviousBatch | null;
}

const REQUIRED: AttributeKey[] = ["village", "district"];

export function ImportSetupStep({
  batch,
  onBuilt,
  onUnauthenticated,
  onCancelBatch,
  initialReimport = null,
}: ImportSetupStepProps) {
  const firstSheet = batch.sheets.find((s) => !s.hidden && s.row_count > 0) ?? batch.sheets[0];
  const [sheetName, setSheetName] = useState(batch.sheet_name ?? firstSheet?.name ?? "");
  const [headerRow, setHeaderRow] = useState(String(batch.header_row ?? 1));
  const [header, setHeader] = useState<HeaderInfo | null>(null);
  const [mapping, setMapping] = useState<Mapping>(batch.mapping ?? {});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [reimport, setReimport] = useState<PreviousBatch | null>(initialReimport);
  // Impor ulang terhadap batch yang sama sudah disetujui sebelumnya: tidak perlu ditanya lagi.
  const pendingReimport = reimport && batch.previous_batch?.id !== reimport.id ? reimport : null;

  function fail(error: unknown) {
    if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
    if (error instanceof ApiError && error.kind === "REIMPORT_CONFIRMATION_REQUIRED") {
      setReimport(parsePreviousBatch(error.details.previous_batch));
      setMessage(null);
      return;
    }
    if (error instanceof ApiError && error.fields.length > 0) {
      setErrors(Object.fromEntries(error.fields.map((f) => [f.field, f.message])));
    }
    setMessage(error instanceof ApiError ? error.message : "Permintaan gagal.");
  }

  async function readHeader(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setMessage(null);
    try {
      const info = await apiRequest<HeaderInfo>(`/api/imports/${batch.id}/header`, {
        method: "POST",
        body: { sheet_name: sheetName, header_row: Number(headerRow) },
      });
      setHeader(info);
      setReimport(info.reimport);
      const keepCurrent =
        batch.mapping && batch.sheet_name === sheetName && batch.header_row === Number(headerRow);
      setMapping(keepCurrent ? batch.mapping ?? {} : info.suggested_mapping);
    } catch (error) {
      setHeader(null);
      fail(error);
    } finally {
      setBusy(false);
    }
  }

  async function buildPreview(ack?: ReimportReason) {
    setBusy(true);
    setErrors({});
    setMessage(null);
    const cleaned = Object.fromEntries(Object.entries(mapping).filter(([, column]) => column));
    try {
      const preview = await apiRequest<PreviewOut>(`/api/imports/${batch.id}/preview`, {
        method: "PUT",
        body: {
          sheet_name: sheetName,
          header_row: Number(headerRow),
          mapping: cleaned,
          ...(ack ? { reimport_ack: { reason: ack } } : {}),
        },
      });
      setReimport(null);
      onBuilt(preview);
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  }

  const columnLabel = (key: string) => header?.columns.find((c) => c.key === key)?.label ?? key;

  return (
    <section className="card detail-section" aria-labelledby="judul-pengaturan">
      <h2 id="judul-pengaturan">Sheet, header, dan pemetaan kolom</h2>
      <div className="p-4">
        <form className="toolbar mb-3 border-0 p-0 shadow-none" onSubmit={readHeader}>
        <label className="toolbar-item">
          <span>Sheet</span>
          <select value={sheetName} onChange={(e) => setSheetName(e.target.value)}>
            {batch.sheets.map((sheet) => (
              <option key={sheet.name} value={sheet.name}>
                {sheet.name} ({sheet.row_count} baris{sheet.hidden ? ", tersembunyi" : ""}
                {sheet.previously_imported ? ", pernah diimpor" : ""})
              </option>
            ))}
          </select>
        </label>
        <label className="toolbar-item">
          <span>Nomor baris header</span>
          <input
            type="number"
            min={1}
            value={headerRow}
            onChange={(e) => setHeaderRow(e.target.value)}
            aria-invalid={Boolean(errors.header_row)}
          />
        </label>
        <div className="toolbar-actions">
          <button type="submit" disabled={busy || !sheetName || Number(headerRow) < 1}>
            Baca header
          </button>
        </div>
      </form>
      {errors.sheet_name || errors.header_row ? (
        <p className="field-error" role="alert">
          {errors.sheet_name ?? errors.header_row}
        </p>
      ) : null}

      {pendingReimport ? (
        <ReimportWarning
          previous={pendingReimport}
          busy={busy}
          onContinue={(reason) => buildPreview(reason)}
          onCancelBatch={onCancelBatch}
        />
      ) : null}

      {header ? (
        <>
          {header.unmapped_duplicates.length > 0 ? (
            <p className="notice-warning">
              Kolom {header.unmapped_duplicates.map(columnLabel).join(", ")} juga cocok dengan atribut yang sudah
              diusulkan dan tidak dipetakan otomatis. Periksa dan pilih kolom yang benar.
            </p>
          ) : null}
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Pemetaan kolom ke atribut acuan</caption>
              <thead>
                <tr>
                  <th scope="col">Atribut acuan</th>
                  <th scope="col">Kolom berkas</th>
                </tr>
              </thead>
              <tbody>
                {ATTRIBUTE_KEYS.map((attribute) => {
                  const error = errors[`mapping.${attribute}`];
                  return (
                    <tr key={attribute}>
                      <td data-label="Atribut acuan" className="cell-primary">
                        {ATTRIBUTE_LABELS[attribute]}
                        {REQUIRED.includes(attribute) ? <span className="field-required"> (wajib)</span> : null}
                      </td>
                      <td data-label="Kolom berkas">
                        <select
                          aria-label={`Kolom untuk ${ATTRIBUTE_LABELS[attribute]}`}
                          aria-invalid={Boolean(error)}
                          value={mapping[attribute] ?? ""}
                          onChange={(e) => setMapping({ ...mapping, [attribute]: e.target.value || undefined })}
                        >
                          <option value="">— tidak dipetakan —</option>
                          {header.columns.map((column) => (
                            <option key={column.key} value={column.key}>
                              {column.key}: {column.label}
                              {header.unmapped_duplicates.includes(column.key) ? " (kolom ganda)" : ""}
                            </option>
                          ))}
                        </select>
                        {error ? <p className="field-error">{error}</p> : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {pendingReimport ? null : (
            <div className="mt-4 flex flex-wrap gap-2 border-t border-line-soft pt-3.5">
              <button type="button" onClick={() => buildPreview()} disabled={busy}>
                {busy ? "Memproses…" : "Bangun pratinjau"}
              </button>
            </div>
          )}
        </>
      ) : null}
      {message ? (
        <p className="alert alert-error" role="alert">
          {message}
        </p>
      ) : null}
      </div>
    </section>
  );
}
