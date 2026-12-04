// Memuat GET /api/reference/form-options (pilihan contoh, atribut wajib, kode alasan).
import { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest } from "../../lib/api";
import type { FormOptions } from "./types";

export type FormOptionsState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; options: FormOptions };

export function useFormOptions(): FormOptionsState & { reload: () => void } {
  const [state, setState] = useState<FormOptionsState>({ status: "loading" });
  const reload = useCallback(() => {
    setState({ status: "loading" });
    apiRequest<FormOptions>("/api/reference/form-options")
      .then((options) => setState({ status: "ready", options }))
      .catch((error: unknown) =>
        setState({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat pilihan formulir." }),
      );
  }, []);
  useEffect(reload, [reload]);
  return { ...state, reload };
}
