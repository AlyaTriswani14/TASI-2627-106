// Bentuk respons usaha dan form-options (contracts/api.md §2, §3.3).
import type { ScaleResult } from "../../components/scaleFormat";

export type { ScaleResult } from "../../components/scaleFormat";

export type OperationalStatus = "AKTIF" | "BERHENTI" | "PINDAH";

export interface Standardization {
  status: string;
  label: string;
}

export interface BusinessListItem {
  id: string;
  business_name: string | null;
  owner_name: string | null;
  business_type_raw: string | null;
  district_name: string;
  village_name: string;
  operational_status: OperationalStatus;
  revision: number;
  last_verified_at: string | null;
  standardization: Standardization;
  // Fitur 002 (contracts 002 §3.2).
  data_origin: string;
  data_origin_label: string;
  import_incomplete: boolean;
  // Skala per kriteria (contracts 002 §2); null hanya sebelum hitung ulang skala pertama.
  scale: ScaleResult | null;
}

export interface BusinessList {
  items: BusinessListItem[];
  page: number;
  page_size: number;
  total: number;
}

export interface BusinessDetail {
  id: string;
  district_code: string;
  village_code: string;
  district_name: string;
  village_name: string;
  owner_name: string | null;
  nik: string | null;
  phone: string | null;
  address: string | null;
  business_name: string | null;
  business_type_raw: string | null;
  main_product_description: string | null;
  years_operating: number | null;
  capital_idr: number | null;
  annual_sales_band: string | null;
  has_nib: boolean | null;
  nib: string | null;
  has_pirt: boolean | null;
  has_halal: boolean | null;
  marketing_channels: string[];
  training_history: string[];
  operational_status: OperationalStatus;
  data_origin: string;
  data_origin_label: string;
  revision: number;
  created_at: string;
  updated_at: string | null;
  last_verified_at: string | null;
  verified_by: { id: string; display_name: string } | null;
  standardization: Standardization;
  // Fitur 002 (contracts 002 §2): asal modal, teks sumber modal (hanya staf), asal impor.
  capital_origin: string | null;
  capital_source_text: string | null;
  import: ImportProvenance | null;
  scale: ScaleResult | null;
}

export interface Option {
  code: string;
  label: string;
}

export interface FormOptions {
  status: string;
  required_submit_fields: string[];
  required_status: string;
  annual_sales_bands: Option[];
  marketing_channels: Option[];
  training_history: Option[];
  operational_statuses: Option[];
  change_reasons: Option[];
  status_change_reasons: Option[];
}

export const STATUS_LABELS: Record<OperationalStatus, string> = {
  AKTIF: "Aktif",
  BERHENTI: "Berhenti",
  PINDAH: "Pindah",
};

export const DATA_ORIGIN_LABELS: Record<string, string> = {
  ISIAN_FORMULIR: "Isian formulir",
  DATA_AWAL_SINTETIS: "Data awal sintetis",
  IMPOR: "Impor",
};

// Asal impor (contracts 002 §2 ImportProvenance). Rincian batch hanya dikirim untuk staf.
export interface ImportProvenance {
  imported_at: string;
  row_number: number;
  incomplete: boolean;
  findings: { field: string; code: string; message: string }[];
  batch_id?: string;
  sheet_name?: string | null;
  file_name?: string | null;
  imported_by?: { id: string; display_name: string } | null;
}

export const CAPITAL_ORIGIN_LABELS: Record<string, string> = {
  ISIAN: "Isian formulir",
  IMPOR_ANGKA_SUMBER: "Angka dari berkas impor",
  IMPOR_NORMALISASI: "Dinormalisasi dari teks berkas impor",
  IMPOR_KOREKSI_STAF: "Dikoreksi staf saat impor",
  IMPOR_DIKOSONGKAN_STAF: "Dikosongkan staf saat impor",
  IMPOR_KOSONG_SUMBER: "Kosong di berkas impor",
};

export interface AuditActor {
  kind: string;
  id: string | null;
  display_name: string;
}

export type AuditChange =
  | { field: string; field_label: string; identity: true }
  | { field: string; field_label: string; redacted: true }
  | { field: string; field_label: string; old: unknown; new: unknown };

export interface AuditEvent {
  id: number;
  action: string;
  action_label: string;
  actor: AuditActor;
  occurred_at: string;
  revision_before: number | null;
  revision_after: number;
  changes: AuditChange[];
  reason: string | null;
  reason_label: string | null;
}

export interface AuditEventList {
  items: AuditEvent[];
}

export type DuplicateMatchReason = "NIK_SAMA" | "NAMA_SAMA";

export interface DuplicateCandidate {
  id: string;
  business_name: string | null;
  owner_name: string | null;
  business_type_raw: string | null;
  match_reasons: DuplicateMatchReason[];
}

export const MATCH_REASON_LABELS: Record<string, string> = {
  NIK_SAMA: "NIK sama",
  NAMA_SAMA: "Nama sama",
};

export function formatMatchReasons(reasons: string[]): string {
  return reasons.map((r) => MATCH_REASON_LABELS[r] ?? r).join(", ");
}

export interface DraftWarning {
  field: string;
  message: string;
}

export interface DraftListItem {
  id: string;
  business_id: string | null;
  label: string;
  updated_at: string;
  revision: number;
}

export interface DraftList {
  items: DraftListItem[];
}

export interface DraftDetail {
  id: string;
  business_id: string | null;
  base_revision: number | null;
  values: Record<string, unknown>;
  revision: number;
  updated_at: string;
  warnings: DraftWarning[];
}

export interface DraftSaveOut {
  id?: string;
  revision: number;
  updated_at: string;
  warnings: DraftWarning[];
}

export function optionLabel(options: Option[], code: string | null): string {
  if (code === null) return "—";
  return options.find((o) => o.code === code)?.label ?? code;
}
