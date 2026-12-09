// Bentuk respons pasangan duplikat (contracts 002 §3.3). Hanya untuk staf dinas.

export type StaffStatus = "BELUM_DITINJAU" | "USAHA_SAMA" | "USAHA_BERBEDA" | "BELUM_PASTI";
export type MarkingStatus = Exclude<StaffStatus, "BELUM_DITINJAU">;
export type PairSource = "FORMULIR" | "IMPOR";

export interface BusinessSummary {
  id: string;
  owner_name: string | null;
  business_name: string | null;
  business_type_raw: string | null;
  data_origin: string;
}

export interface PairVillage {
  code: string;
  name: string | null;
  district_code: string;
  district_name: string | null;
}

export interface DuplicatePairItem {
  id: string;
  source: PairSource;
  match_reasons: string[];
  staff_status: StaffStatus;
  staff_status_label: string;
  staff_status_version: number;
  village: PairVillage;
  business: BusinessSummary;
  candidate: BusinessSummary;
  created_at: string;
}

export interface DuplicatePairPage {
  items: DuplicatePairItem[];
  page: number;
  page_size: number;
  total: number;
}

export interface Marking {
  version: number;
  status: MarkingStatus;
  status_label: string;
  reason: string;
  reason_label: string | null;
  decided_by: { display_name: string };
  decided_at: string;
}

export interface DuplicatePairDetail extends DuplicatePairItem {
  markings: Marking[];
  decision: string;
  decided_at: string;
  continue_reason: string | null;
  continue_reason_label: string | null;
  has_operator_explanation: boolean;
}
