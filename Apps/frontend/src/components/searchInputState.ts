// Helper murni untuk status pencarian live (indikator sibuk & padding input agar teks tidak tertumpuk).

export type KbliResultsStatus = "idle" | "loading" | "error" | "ready";

/**
 * Menentukan apakah pencarian daftar UMKM (mode tombol Cari eksplisit) sedang memuat hasil kata kunci.
 */
export function isBusinessSearchBusy(
  activeSearch: string,
  refreshing: boolean,
  initialLoading: boolean,
): boolean {
  return (refreshing || initialLoading) && activeSearch.trim().length > 0;
}

/**
 * Menentukan apakah bilah pencarian KBLI sedang menunggu debounce atau hasil pencarian.
 */
export function isKbliSearchBusy(
  normalizedInput: string,
  level: string,
  criteria: { q: string; level: string } | null,
  resultsStatus: KbliResultsStatus,
): boolean {
  const shouldHaveCriteria = Boolean(normalizedInput || level !== "SEMUA");
  const isDebouncing = shouldHaveCriteria
    ? !criteria || criteria.q !== normalizedInput || criteria.level !== level
    : criteria !== null;
  return isDebouncing || (criteria !== null && resultsStatus === "loading");
}

/**
 * Menentukan padding kanan input pencarian supaya indikator "Mencari…" dan tombol bersihkan tidak bertumpuk.
 */
export function searchInputPaddingClass(hasValue: boolean, isBusy: boolean): string {
  if (hasValue && isBusy) return "pr-36";
  if (!hasValue && isBusy) return "pr-28";
  if (hasValue && !isBusy) return "pr-12";
  return "";
}
