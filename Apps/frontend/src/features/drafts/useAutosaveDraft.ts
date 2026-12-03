// Simpan otomatis draf server 2 detik setelah berhenti mengetik dan tombol Simpan draf (T086).
// Hanya aktif saat tersambung; tidak pernah menampilkan pesan tersimpan saat terputus.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, apiRequest } from "../../lib/api";
import { useOnlineStatus } from "../../lib/useOnlineStatus";
import type { FormValues } from "../../lib/validation";
import type { DraftSaveOut, DraftWarning } from "../businesses/types";

export interface InitialDraftState {
  id: string;
  revision: number;
  updatedAt: string;
  warnings: DraftWarning[];
}

interface UseAutosaveDraftOptions {
  values: FormValues;
  changeSeq: number;
  businessId: string | null;
  baseRevision: number | null;
  initialDraft: InitialDraftState | null;
  disabled: boolean;
  onSessionExpired: () => void;
}

export function useAutosaveDraft({
  values,
  changeSeq,
  businessId,
  baseRevision,
  initialDraft,
  disabled,
  onSessionExpired,
}: UseAutosaveDraftOptions) {
  const online = useOnlineStatus();
  const [draftId, setDraftId] = useState<string | null>(initialDraft?.id ?? null);
  const [draftRevision, setDraftRevision] = useState<number | null>(initialDraft?.revision ?? null);
  const [savedAt, setSavedAt] = useState<string | null>(initialDraft?.updatedAt ?? null);
  const [warnings, setWarnings] = useState<DraftWarning[]>(initialDraft?.warnings ?? []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);

  const savedSeqRef = useRef(0);
  const latestSeqRef = useRef(changeSeq);
  latestSeqRef.current = changeSeq;
  const inFlightRef = useRef(false);
  const stateRef = useRef({ draftId, draftRevision, values, businessId, baseRevision, online, conflict });
  stateRef.current = { draftId, draftRevision, values, businessId, baseRevision, online, conflict };

  const saveDraft = useCallback(
    async (targetSeq: number = latestSeqRef.current): Promise<boolean> => {
      const snap = stateRef.current;
      if (!snap.online) {
        setError("Koneksi terputus. Draf belum disimpan ke server.");
        return false;
      }
      if (snap.conflict || inFlightRef.current) return false;

      inFlightRef.current = true;
      setSaving(true);
      setError(null);
      try {
        let res: DraftSaveOut;
        if (snap.draftId && snap.draftRevision !== null) {
          res = await apiRequest<DraftSaveOut>(`/api/drafts/${snap.draftId}`, {
            method: "PUT",
            body: { values: snap.values, revision: snap.draftRevision },
          });
        } else {
          res = await apiRequest<DraftSaveOut>("/api/drafts", {
            method: "POST",
            body: {
              business_id: snap.businessId ?? undefined,
              base_revision: snap.baseRevision ?? undefined,
              values: snap.values,
            },
          });
          if (res.id) setDraftId(res.id);
        }
        setDraftRevision(res.revision);
        setSavedAt(res.updated_at);
        setWarnings(res.warnings);
        savedSeqRef.current = Math.max(savedSeqRef.current, targetSeq);
        return true;
      } catch (err: unknown) {
        if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") {
          onSessionExpired();
          return false;
        }
        if (err instanceof ApiError && err.kind === "REVISION_CONFLICT") {
          setConflict(true);
          setError("Draf ini sudah diubah di tab atau sesi lain. Muat ulang draf dari halaman /draf.");
          return false;
        }
        setError(err instanceof ApiError ? err.message : "Gagal menyimpan draf.");
        return false;
      } finally {
        inFlightRef.current = false;
        setSaving(false);
      }
    },
    [onSessionExpired],
  );

  useEffect(() => {
    if (disabled || !online || conflict) return;
    if (changeSeq <= savedSeqRef.current) return;
    const timer = window.setTimeout(() => {
      void saveDraft(changeSeq);
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [changeSeq, online, conflict, disabled, saveDraft]);

  return {
    online,
    draftId,
    draftRevision,
    savedAt,
    warnings,
    saving,
    error,
    conflict,
    saveDraft: () => saveDraft(latestSeqRef.current),
  };
}
