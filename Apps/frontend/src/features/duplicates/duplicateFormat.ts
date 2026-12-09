// Label status/alasan penandaan dan parser antrean pasangan duplikat (T074; data-model 002 §8).
// Tidak ada tindakan gabung atau hapus: penandaan staf tidak mengubah usaha.
import type { DuplicatePairItem, DuplicatePairPage, MarkingStatus, PairSource, StaffStatus } from "./types";

export const STAFF_STATUS_LABELS: Record<StaffStatus, string> = {
  BELUM_DITINJAU: "Belum ditinjau",
  USAHA_SAMA: "Usaha sama",
  USAHA_BERBEDA: "Usaha berbeda",
  BELUM_PASTI: "Belum pasti",
};
export const STAFF_STATUSES: StaffStatus[] = ["BELUM_DITINJAU", "USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"];
export const MARKING_STATUSES: MarkingStatus[] = ["USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"];

export const MARKING_REASON_LABELS: Record<string, string> = {
  NIK_DAN_USAHA_SAMA: "NIK dan usaha sama",
  KONFIRMASI_LAPANGAN: "Konfirmasi lapangan",
  PEMILIK_ATAU_JENIS_BERBEDA: "Pemilik atau jenis usaha berbeda",
  INFORMASI_BELUM_CUKUP: "Informasi belum cukup",
};

const MARKING_REASONS_BY_STATUS: Record<MarkingStatus, string[]> = {
  USAHA_SAMA: ["NIK_DAN_USAHA_SAMA", "KONFIRMASI_LAPANGAN"],
  USAHA_BERBEDA: ["PEMILIK_ATAU_JENIS_BERBEDA", "KONFIRMASI_LAPANGAN"],
  BELUM_PASTI: ["INFORMASI_BELUM_CUKUP"],
};

export function reasonsForStatus(status: MarkingStatus): { code: string; label: string }[] {
  return MARKING_REASONS_BY_STATUS[status].map((code) => ({ code, label: MARKING_REASON_LABELS[code] }));
}

export const SOURCE_LABELS: Record<PairSource, string> = {
  FORMULIR: "Formulir operator",
  IMPOR: "Impor staf",
};

export const CONTINUE_REASON_LABELS: Record<string, string> = {
  USAHA_BERBEDA_MENURUT_SUMBER: "Usaha berbeda menurut sumber",
  PERLU_PENINJAUAN_STAF: "Perlu peninjauan staf",
};
export const CONTINUE_REASONS = Object.keys(CONTINUE_REASON_LABELS) as (
  | "USAHA_BERBEDA_MENURUT_SUMBER"
  | "PERLU_PENINJAUAN_STAF"
)[];

const MATCH_REASON_LABELS: Record<string, string> = {
  NIK_SAMA: "NIK sama",
  NAMA_SAMA: "nama sama",
  NAMA_JENIS_SAMA: "nama pengusaha dan jenis usaha sama",
};

export function matchReasonsText(reasons: string[]): string {
  return reasons.map((r) => MATCH_REASON_LABELS[r] ?? r).join(", ");
}

export interface DuplicateMatch {
  kind: "BARIS" | "USAHA";
  ref: number | string;
  reasons: string[];
}

/** Kandidat pada baris pratinjau impor (data-model §4 `duplicate_matches`). */
export function duplicateMatchText(match: DuplicateMatch): string {
  const where = match.kind === "BARIS" ? `Baris ${match.ref} dalam berkas` : "Usaha yang sudah terdata";
  return `${where}: ${matchReasonsText(match.reasons)}`;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function checkItem(value: unknown): DuplicatePairItem {
  if (
    !isObject(value) ||
    typeof value.id !== "string" ||
    typeof value.staff_status !== "string" ||
    typeof value.staff_status_version !== "number" ||
    !isObject(value.village) ||
    !isObject(value.business) ||
    !isObject(value.candidate)
  ) {
    throw new Error("Respons pasangan duplikat tidak sesuai bentuk yang diharapkan.");
  }
  return value as unknown as DuplicatePairItem;
}

export function parsePairPage(value: unknown): DuplicatePairPage {
  if (!isObject(value) || !Array.isArray(value.items) || typeof value.total !== "number") {
    throw new Error("Respons antrean duplikat tidak sesuai bentuk yang diharapkan.");
  }
  return { ...(value as unknown as DuplicatePairPage), items: value.items.map(checkItem) };
}
