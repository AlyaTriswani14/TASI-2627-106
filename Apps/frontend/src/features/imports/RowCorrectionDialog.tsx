// Koreksi satu baris pratinjau (T049; contracts 002 §3.1 PATCH rows). Nilai sumber tidak berubah;
// koreksi dicatat dengan pengoreksi dan waktunya. Desa dipilih dari referensi wilayah aktif.
// Fase 5 (T073): kandidat duplikat ditampilkan beserta alasannya; staf memilih "impor sebagai usaha
// terpisah" (alasan wajib) atau "kecualikan". Tidak ada penggabungan usaha.
import { useEffect, useRef, useState } from "react";
import { ModalDialog } from "../../components/ModalDialog";
import { ApiError, apiRequest } from "../../lib/api";
import { CONTINUE_REASON_LABELS, CONTINUE_REASONS, duplicateMatchText } from "../duplicates/duplicateFormat";
import { attributeLabel, formatCell, sourceValue } from "./importFormat";
import type { ImportRow, Mapping, RowAction, RowActionOut } from "./types";

interface RegionItem {
  code: string;
  name: string;
}

interface RowCorrectionDialogProps {
  batchId: string;
  row: ImportRow;
  mapping: Mapping;
  onApplied: (result: RowActionOut) => void;
  onClose: () => void;
  onUnauthenticated: () => void;
}

export function RowCorrectionDialog({ batchId, row, mapping, onApplied, onClose, onUnauthenticated }: RowCorrectionDialogProps) {
  const [districts, setDistricts] = useState<RegionItem[]>([]);
  const [villages, setVillages] = useState<RegionItem[]>([]);
  const [districtCode, setDistrictCode] = useState("");
  const [villageCode, setVillageCode] = useState("");
  const [applyAll, setApplyAll] = useState(false);
  const [capital, setCapital] = useState("");
  const [continueReason, setContinueReason] = useState<(typeof CONTINUE_REASONS)[number] | "">("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const hasRegionProblem = row.findings.some((f) => f.field === "village");
  const hasCapital = Boolean(mapping.capital);
  const excluded = row.status === "DIKECUALIKAN";

  useEffect(() => {
    apiRequest<{ items: RegionItem[] }>("/api/reference/districts")
      .then((data) => setDistricts(data.items))
      .catch(() => setDistricts([]));
  }, []);

  useEffect(() => {
    setVillageCode("");
    if (!districtCode) return setVillages([]);
    apiRequest<{ items: RegionItem[] }>(`/api/reference/villages?district_code=${encodeURIComponent(districtCode)}`)
      .then((data) => setVillages(data.items))
      .catch(() => setVillages([]));
  }, [districtCode]);

  async function send(action: RowAction) {
    setBusy(true);
    setError(null);
    try {
      const result = await apiRequest<RowActionOut>(`/api/imports/${batchId}/rows/${row.row_number}`, {
        method: "PATCH",
        body: action,
      });
      onApplied(result);
    } catch (err) {
      if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") return onUnauthenticated();
      const fieldMessage = err instanceof ApiError ? err.fields[0]?.message : undefined;
      setError(fieldMessage ?? (err instanceof ApiError ? err.message : "Koreksi gagal disimpan."));
    } finally {
      setBusy(false);
    }
  }

  const capitalNumber = /^\d+$/.test(capital) ? Number(capital) : null;

  return (
    <ModalDialog
      labelledBy="judul-koreksi"
      onClose={onClose}
      closeDisabled={busy}
      initialFocusRef={headingRef}
      maxWidthClass="max-w-[36rem]"
      className="border-l-[5px] border-l-brand"
    >
      <h2 id="judul-koreksi" ref={headingRef} tabIndex={-1} className="mt-0 focus-visible:outline-offset-4">
        Koreksi baris {row.row_number}
      </h2>
        <ul className="finding-list">
          {row.findings.map((f) => (
            <li key={`${f.field}-${f.code}`} className={`finding finding-${f.severity.toLowerCase()}`}>
              <strong>{attributeLabel(f.field)}:</strong> {f.message}
            </li>
          ))}
        </ul>

        {hasRegionProblem || row.findings.some((f) => f.code === "WILAYAH_DIKOREKSI") ? (
          <fieldset className="form-group">
            <legend>Pilih desa dari referensi</legend>
            <p className="muted">
              Sumber: {sourceValue(row, mapping, "village")} / {sourceValue(row, mapping, "district")}
            </p>
            <label className="field">
              <span>Kecamatan</span>
              <select value={districtCode} onChange={(e) => setDistrictCode(e.target.value)}>
                <option value="">Pilih kecamatan</option>
                {districts.map((d) => (
                  <option key={d.code} value={d.code}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Desa</span>
              <select value={villageCode} disabled={!districtCode} onChange={(e) => setVillageCode(e.target.value)}>
                <option value="">Pilih desa</option>
                {villages.map((v) => (
                  <option key={v.code} value={v.code}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="checkbox">
              <input type="checkbox" checked={applyAll} onChange={(e) => setApplyAll(e.target.checked)} />
              Terapkan ke semua baris dengan pasangan desa dan kecamatan sumber yang sama
            </label>
            <button
              type="button"
              disabled={busy || !villageCode}
              onClick={() => send({ action: "PILIH_DESA", village_code: villageCode, apply_to_same_source: applyAll })}
            >
              Simpan desa
            </button>
          </fieldset>
        ) : null}

        {row.duplicate_matches.length > 0 ? (
          <fieldset className="form-group">
            <legend>Kemungkinan duplikat</legend>
            <ul className="finding-list">
              {row.duplicate_matches.map((match) => (
                <li key={`${match.kind}-${match.ref}`}>{duplicateMatchText(match)}</li>
              ))}
            </ul>
            <p className="muted">
              Usaha tidak digabung otomatis. Pilih salah satu; pasangan yang diimpor terpisah masuk antrean duplikat staf.
            </p>
            {CONTINUE_REASONS.map((reason) => (
              <label key={reason} className="checkbox">
                <input
                  type="radio"
                  name="alasan-impor-terpisah"
                  checked={continueReason === reason}
                  onChange={() => setContinueReason(reason)}
                />
                {CONTINUE_REASON_LABELS[reason]}
              </label>
            ))}
            <div className="actions">
              <button
                type="button"
                disabled={busy || !continueReason}
                onClick={() => continueReason && send({ action: "DUPLIKAT_IMPOR_TERPISAH", reason: continueReason })}
              >
                Impor sebagai usaha terpisah
              </button>
              <button type="button" className="button-secondary" disabled={busy} onClick={() => send({ action: "DUPLIKAT_KECUALIKAN" })}>
                Kecualikan baris (duplikat)
              </button>
            </div>
          </fieldset>
        ) : null}

        {hasCapital ? (
          <fieldset className="form-group">
            <legend>Modal</legend>
            <p className="muted">Sumber: {formatCell(row.source[mapping.capital ?? ""])}</p>
            <label className="field">
              <span>Modal koreksi (rupiah, bukan omzet)</span>
              <input inputMode="numeric" value={capital} onChange={(e) => setCapital(e.target.value.trim())} />
            </label>
            <div className="actions">
              <button
                type="button"
                disabled={busy || capitalNumber === null}
                onClick={() => capitalNumber !== null && send({ action: "ISI_MODAL", capital_idr: capitalNumber })}
              >
                Simpan modal
              </button>
              <button type="button" className="button-secondary" disabled={busy} onClick={() => send({ action: "MODAL_KOSONG" })}>
                Impor dengan modal kosong
              </button>
            </div>
          </fieldset>
        ) : null}

        <div className="mt-4 flex flex-wrap gap-2 border-t border-line-soft pt-4">
          {excluded ? (
            <button type="button" className="button-secondary" disabled={busy} onClick={() => send({ action: "BATAL_KECUALIKAN" })}>
              Batalkan pengecualian
            </button>
          ) : (
            <button type="button" className="button-secondary" disabled={busy} onClick={() => send({ action: "KECUALIKAN" })}>
              Kecualikan baris ini
            </button>
          )}
          <button type="button" className="button-secondary" onClick={onClose}>
            Tutup
          </button>
        </div>
        {error ? (
          <p className="alert alert-error" role="alert">
            {error}
          </p>
        ) : null}
    </ModalDialog>
  );
}
