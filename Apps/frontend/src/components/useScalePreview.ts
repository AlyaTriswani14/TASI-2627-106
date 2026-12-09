// Pratinjau skala di formulir (T094; R23): GET /api/scale-preview ditunda 300 ms setelah modal atau
// kisaran berubah. Kegagalan pratinjau hanya ditampilkan sebagai catatan dan tidak menghalangi
// penyimpanan. Nilai tidak dicatat di log server (hanya pola rute).
import { useEffect, useState } from "react";
import { apiRequest } from "../lib/api";
import { scalePreviewQuery, type ScaleResult } from "./scaleFormat";

export const SCALE_PREVIEW_DELAY_MS = 300;

export type ScalePreviewState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "ready"; scale: ScaleResult }
  | { status: "error" };

function parseCapital(raw: string): number | null {
  const text = raw.trim();
  if (!/^\d+$/.test(text)) return null;
  const value = Number(text);
  return Number.isSafeInteger(value) ? value : null;
}

export function useScalePreview(capitalRaw: string, band: string): ScalePreviewState {
  const [state, setState] = useState<ScalePreviewState>({ status: "idle" });

  useEffect(() => {
    let cancelled = false;
    const query = scalePreviewQuery(parseCapital(capitalRaw), band || null);
    const timer = window.setTimeout(() => {
      setState({ status: "loading" });
      apiRequest<ScaleResult>(`/api/scale-preview${query ? `?${query}` : ""}`)
        .then((scale) => {
          if (!cancelled) setState({ status: "ready", scale });
        })
        .catch(() => {
          if (!cancelled) setState({ status: "error" });
        });
    }, SCALE_PREVIEW_DELAY_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [capitalRaw, band]);

  return state;
}
