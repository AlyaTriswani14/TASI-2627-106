// Bentuk respons impor (contracts 002 §2, §3.1). Hanya untuk staf dinas.
import type { DuplicateMatch } from "../duplicates/duplicateFormat";

export type BatchStatus = "UNGGAHAN" | "PRATINJAU" | "DIKONFIRMASI" | "DIBATALKAN";
export type RowStatus = "VALID" | "VALID_DENGAN_TEMUAN" | "BERMASALAH" | "DIKECUALIKAN";
export type AttributeKey =
  | "no"
  | "owner_name"
  | "nik"
  | "address"
  | "village"
  | "district"
  | "business_type"
  | "nib"
  | "capital"
  | "phone"
  | "note";
export type Mapping = Partial<Record<AttributeKey, string>>;

export interface UserRef {
  id: string;
  display_name: string;
}

export interface PreviousBatch {
  id: string;
  committed_at: string;
  committed_by: { display_name: string };
  created_count: number;
}

export interface SheetInfo {
  name: string;
  hidden: boolean;
  row_count: number;
  previously_imported: PreviousBatch | null;
}

export interface BatchSummary {
  valid: number;
  valid_with_findings: number;
  problem: number;
  excluded: number;
  skipped_blank: number;
}

export interface ImportBatchListItem {
  id: string;
  status: BatchStatus;
  file_name: string | null;
  file_sha256: string;
  file_size: number;
  sheet_name: string | null;
  header_row: number | null;
  summary: Partial<BatchSummary>;
  previous_batch: PreviousBatch | null;
  reimport_reason: string | null;
  uploaded_by: UserRef;
  uploaded_at: string;
  committed_by: UserRef | null;
  committed_at: string | null;
  created_count: number | null;
  capital_rule_version: string | null;
  synonyms_version: string | null;
}

export interface ImportBatch extends ImportBatchListItem {
  sheets: SheetInfo[];
  mapping: Mapping | null;
}

export interface BatchEvent {
  action: string;
  action_label: string;
  actor: { display_name: string };
  occurred_at: string;
  counts: Record<string, number>;
  reason: string | null;
  reason_label: string | null;
}

export interface ImportBatchDetail extends ImportBatch {
  events: BatchEvent[];
}

export interface BatchPage {
  items: ImportBatchListItem[];
  page: number;
  page_size: number;
  total: number;
}

export interface ColumnInfo {
  key: string;
  header: string | null;
  label: string;
}

export interface HeaderInfo {
  columns: ColumnInfo[];
  suggested_mapping: Mapping;
  unmapped_duplicates: string[];
  reimport: PreviousBatch | null;
}

export interface SourceCell {
  t: string;
  v: string | null;
}

export interface Finding {
  field: string;
  code: string;
  severity: "MASALAH" | "TEMUAN";
  message: string;
}

export interface Correction {
  field: string;
  action: string;
  value: string | number | null;
  by: string;
  at: string;
  stale: boolean;
  /** Dibatalkan karena pemetaan atributnya dipindah ke kolom sumber lain (KT-87 revisi). */
  cancelled?: boolean;
  cancelled_reason?: string;
  columns?: Record<string, string | null>;
}

export interface ImportRow {
  row_number: number;
  status: RowStatus;
  source: Record<string, SourceCell>;
  mapped: Record<string, unknown>;
  findings: Finding[];
  corrections: Correction[];
  duplicate_matches: DuplicateMatch[];
  duplicate_decision: string | null;
}

export interface RowPage {
  items: ImportRow[];
  page: number;
  page_size: number;
  total: number;
}

export interface PreviewState {
  batch: ImportBatch;
  stale_corrections: number;
}

export interface PreviewOut extends ImportBatch {
  stale_corrections: number;
  cancelled_corrections: number;
}

export interface RowActionOut {
  rows: ImportRow[];
  summary: BatchSummary;
}

export type RowAction =
  | { action: "PILIH_DESA"; village_code: string; apply_to_same_source?: boolean }
  | { action: "ISI_MODAL"; capital_idr: number }
  | { action: "MODAL_KOSONG" }
  | { action: "KECUALIKAN" }
  | { action: "BATAL_KECUALIKAN" }
  | { action: "DUPLIKAT_IMPOR_TERPISAH"; reason: "USAHA_BERBEDA_MENURUT_SUMBER" | "PERLU_PENINJAUAN_STAF" }
  | { action: "DUPLIKAT_KECUALIKAN" };
