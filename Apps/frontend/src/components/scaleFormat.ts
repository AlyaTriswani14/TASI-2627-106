// Format skala usaha per kriteria (contracts 002 §2 ScaleResult; FR-025, FR-028, R23).
// Skala dihitung di server; di sini hanya teks tampilan. Tidak ada skala tunggal: modal dan
// penjualan tahunan selalu ditampilkan terpisah.

export interface ScaleCriterion {
  value: string;
  label: string;
  reason: string | null;
  reason_label: string | null;
}

export interface ScaleResult {
  by_capital: ScaleCriterion;
  by_sales: ScaleCriterion;
  rule_version: string;
  rule_is_example: boolean;
  single_policy_status: string;
  note: string;
  // Tidak ada pada respons GET /api/scale-preview.
  computed_at?: string | null;
}

export const SCALE_EXAMPLE_LABEL = "contoh, menunggu konfirmasi dinas";
export const UNDETERMINED = "BELUM_DAPAT_DITENTUKAN";

function lowerFirst(text: string): string {
  return text.charAt(0).toLowerCase() + text.slice(1);
}

export function scaleCriterionText(criterion: ScaleCriterion): string {
  if (criterion.value === UNDETERMINED && criterion.reason_label) {
    return `${criterion.label} (${lowerFirst(criterion.reason_label)})`;
  }
  return criterion.label;
}

export function scaleSummaryLines(scale: ScaleResult): { label: string; text: string }[] {
  return [
    { label: "Menurut modal", text: scaleCriterionText(scale.by_capital) },
    { label: "Menurut penjualan tahunan", text: scaleCriterionText(scale.by_sales) },
  ];
}

export function scaleRuleText(scale: ScaleResult): string {
  const base = `Aturan ${scale.rule_version}`;
  return scale.rule_is_example ? `${base} (${SCALE_EXAMPLE_LABEL})` : base;
}

function compactLabel(criterion: ScaleCriterion): string {
  return criterion.value === UNDETERMINED ? lowerFirst(criterion.label) : criterion.label;
}

export function scaleCompactText(scale: ScaleResult | null): string {
  if (!scale) return "Belum dihitung";
  return `Modal: ${compactLabel(scale.by_capital)} · Penjualan: ${compactLabel(scale.by_sales)}`;
}

export function scalePreviewQuery(capital: number | null, band: string | null): string {
  const params = new URLSearchParams();
  if (capital !== null && Number.isInteger(capital) && capital >= 0) {
    params.set("capital_idr", String(capital));
  }
  if (band) params.set("annual_sales_band", band);
  return params.toString();
}
