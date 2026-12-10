// Klien referensi KBLI 2025 melalui `apiRequest` (contracts 003 §2.2–§2.4).
// Kata kunci dikirim sebagai query API (tidak dicatat server, R5), tetapi tidak pernah ditulis ke URL
// halaman kecuali berbentuk kode (FR-013; lihat `codeFromQuery`).
import { apiRequest } from "../../lib/api";
import type { KbliCategories, KbliDetail, KbliLevelFilter, KbliSearchPage } from "./types";

export const KBLI_PAGE_SIZE = 20;

export function fetchKbliCategories(signal?: AbortSignal): Promise<KbliCategories> {
  return apiRequest<KbliCategories>("/api/reference/kbli/categories", { signal });
}

export function searchKbli(
  params: { q: string; level: KbliLevelFilter; page: number },
  signal?: AbortSignal,
): Promise<KbliSearchPage> {
  const query = new URLSearchParams({
    level: params.level,
    page: String(params.page),
    page_size: String(KBLI_PAGE_SIZE),
  });
  if (params.q) query.set("q", params.q);
  return apiRequest<KbliSearchPage>(`/api/reference/kbli?${query.toString()}`, { signal });
}

export function fetchKbliDetail(code: string, signal?: AbortSignal): Promise<KbliDetail> {
  return apiRequest<KbliDetail>(`/api/reference/kbli/${encodeURIComponent(code)}`, { signal });
}
