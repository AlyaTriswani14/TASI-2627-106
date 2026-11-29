// Bentuk respons usaha dan form-options (contracts/api.md §2, §3.3).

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

export function optionLabel(options: Option[], code: string | null): string {
  if (code === null) return "—";
  return options.find((o) => o.code === code)?.label ?? code;
}
