// Helper murni manajemen fokus & penutupan modal untuk aksesibilitas papan ketik (WCAG 2.1 AA, KT-182).

export const FOCUSABLE_SELECTOR =
  "a[href], button:not(:disabled), input:not(:disabled):not([type='hidden']), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex='-1'])";

/**
 * Menghitung indeks fokus berikutnya ketika tombol Tab / Shift+Tab ditekan di dalam modal.
 * Mengembalikan `null` jika peramban dapat memindahkan fokus secara alami.
 */
export function resolveTabWrapIndex(count: number, activeIndex: number, shiftKey: boolean): number | null {
  if (count <= 0) return null;
  if (activeIndex < 0) return shiftKey ? count - 1 : 0;
  if (!shiftKey && activeIndex >= count - 1) return 0;
  if (shiftKey && activeIndex <= 0) return count - 1;
  return null;
}

/**
 * Menentukan apakah modal dapat ditutup melalui Escape atau klik area latar.
 */
export function shouldDismissOnEscape(hasOnClose: boolean, closeDisabled: boolean): boolean {
  return hasOnClose && !closeDisabled;
}
