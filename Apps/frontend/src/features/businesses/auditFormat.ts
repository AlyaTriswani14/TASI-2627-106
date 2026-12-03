// Pemformatan tampilan perubahan audit di sisi klien (T071).
import { formatRupiah, formatYesNo } from "../../lib/format";
import {
  DATA_ORIGIN_LABELS,
  optionLabel,
  STATUS_LABELS,
  type AuditChange,
  type FormOptions,
  type OperationalStatus,
} from "./types";

export function isMaskedChange(
  change: AuditChange,
): change is { field: string; field_label: string; identity: true } | { field: string; field_label: string; redacted: true } {
  return "identity" in change || "redacted" in change;
}

export function formatAuditValue(
  field: string,
  value: unknown,
  options: FormOptions | null,
): string {
  if (value === null || value === undefined) return "—";
  if (field === "capital_idr" && typeof value === "number") return formatRupiah(value);
  if (field === "years_operating" && typeof value === "number") return `${value} tahun`;
  if ((field === "has_nib" || field === "has_pirt" || field === "has_halal") && typeof value === "boolean") {
    return formatYesNo(value);
  }
  if (field === "operational_status" && typeof value === "string") {
    return STATUS_LABELS[value as OperationalStatus] ?? value;
  }
  if (field === "data_origin" && typeof value === "string") {
    return DATA_ORIGIN_LABELS[value] ?? value;
  }
  if (field === "annual_sales_band" && typeof value === "string") {
    return options ? optionLabel(options.annual_sales_bands, value) : value;
  }
  if ((field === "marketing_channels" || field === "training_history") && Array.isArray(value)) {
    if (value.length === 0) return "—";
    const list = options ? options[field] : null;
    return value.map((code) => (list && typeof code === "string" ? optionLabel(list, code) : String(code))).join(", ");
  }
  return String(value);
}

export function formatRevisionStep(before: number | null, after: number): string {
  return before === null ? `Revisi ${after}` : `Revisi ${before} → ${after}`;
}
