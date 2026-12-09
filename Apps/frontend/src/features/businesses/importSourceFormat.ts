// Panel "Nilai sumber impor" khusus staf (T060, T063; US2-1, FR-014, FR-030).
// Nilai sumber ditampilkan berdampingan dengan nilai terkini usaha. Hanya atribut usaha yang
// dipetakan yang tampil; nilai kosong tetap null (komponen menampilkan "—").
import { formatRupiah } from "../../lib/format";
import { ATTRIBUTE_LABELS } from "../imports/importFormat";
import type { AttributeKey, Correction, Mapping, SourceCell } from "../imports/types";

export interface ImportSource {
  batch_id: string;
  sheet_name: string | null;
  row_number: number;
  source: Record<string, SourceCell>;
  header_columns: { key: string; header: string | null }[];
  mapping: Mapping;
  corrections: Correction[];
  capital_source_text: string | null;
}

export interface CurrentValues {
  owner_name: string | null;
  nik: string | null;
  address: string | null;
  village_name: string | null;
  district_name: string | null;
  business_type_raw: string | null;
  nib: string | null;
  capital_idr: number | null;
  phone: string | null;
}

export interface ImportSourceRow {
  attribute: AttributeKey;
  label: string;
  column: string;
  sourceText: string | null;
  currentText: string | null;
  corrected: boolean;
  differs: boolean;
}

// Atribut acuan yang punya padanan atribut usaha; "no" dan "note" hanya ada di sumber.
const BUSINESS_ATTRIBUTES: [AttributeKey, keyof CurrentValues][] = [
  ["owner_name", "owner_name"],
  ["nik", "nik"],
  ["address", "address"],
  ["village", "village_name"],
  ["district", "district_name"],
  ["business_type", "business_type_raw"],
  ["nib", "nib"],
  ["capital", "capital_idr"],
  ["phone", "phone"],
];

// Koreksi pratinjau → atribut yang terdampak (koreksi desa menetapkan desa dan kecamatan).
const CORRECTED_ATTRIBUTES: Record<string, AttributeKey[]> = {
  village: ["village", "district"],
  capital: ["capital"],
};

function cellText(cell: SourceCell | undefined): string | null {
  if (!cell || cell.v === null) return null;
  const text = String(cell.v).trim();
  return text === "" ? null : text;
}

function normalize(text: string | null): string {
  return (text ?? "").replace(/\s+/g, " ").trim().toLowerCase();
}

export function importSourceRows(source: ImportSource, current: CurrentValues): ImportSourceRow[] {
  const corrected = new Set<AttributeKey>();
  for (const correction of source.corrections) {
    if (correction.stale || correction.cancelled) continue;
    for (const attribute of CORRECTED_ATTRIBUTES[correction.field] ?? []) corrected.add(attribute);
  }
  const rows: ImportSourceRow[] = [];
  for (const [attribute, field] of BUSINESS_ATTRIBUTES) {
    const column = source.mapping[attribute];
    if (!column) continue;
    const sourceText = cellText(source.source[column]);
    const value = current[field];
    let currentText: string | null;
    let differs: boolean;
    if (attribute === "capital") {
      const amount = value as number | null;
      currentText = amount === null ? null : formatRupiah(amount);
      const sourceDigits = sourceText ? sourceText.replace(/\D/g, "") : "";
      differs = sourceDigits !== (amount === null ? "" : String(amount));
    } else {
      currentText = (value as string | null) ?? null;
      differs = normalize(sourceText) !== normalize(currentText);
    }
    rows.push({
      attribute,
      label: ATTRIBUTE_LABELS[attribute],
      column,
      sourceText,
      currentText,
      corrected: corrected.has(attribute),
      differs,
    });
  }
  return rows;
}
