// Penentu visibilitas fitur impor per peran (fitur 002, US6, FR-029–FR-030; T100–T101).
// Hanya mengatur tampilan; server tetap penentu akses (403/404 pada contracts 002 §4).
import type { Role } from "../auth/AuthProvider";

export const IMPORT_ACCESS_DENIED_MESSAGE =
  "Akses ditolak. Halaman ini hanya untuk staf dinas.";

/** Menu "Impor data"/"Duplikat" serta rute /impor* dan /duplikat* hanya untuk staf dinas. */
export function canAccessImports(role: Role | null | undefined): boolean {
  return role === "STAF_DINAS";
}

export interface ImportDetailVisibility {
  /** Berkas, sheet, pengimpor, dan tautan batch pada detail usaha impor. */
  showBatchDetails: boolean;
  /** Meminta `GET /api/businesses/{id}/import-source` dan menampilkan panel nilai sumber. */
  loadImportSource: boolean;
  /** Teks modal di sumber (`capital_source_text`). */
  showCapitalSourceText: boolean;
}

/**
 * Bagian detail usaha impor yang boleh tampil. Operator desa hanya melihat waktu impor, nomor
 * baris, tanda belum lengkap, dan temuan; rincian batch dan nilai sumber khusus staf dinas.
 * `isImported` false → tidak ada bagian impor yang diminta atau ditampilkan.
 */
export function importDetailVisibility(
  role: Role | null | undefined,
  isImported: boolean,
): ImportDetailVisibility {
  const staff = canAccessImports(role);
  return {
    showBatchDetails: staff && isImported,
    loadImportSource: staff && isImported,
    showCapitalSourceText: staff,
  };
}
