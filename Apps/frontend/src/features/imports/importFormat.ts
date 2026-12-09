// Label dan parser impor di sisi klien (T046). Pesan temuan per baris tetap berasal dari server
// (katalog `findings.py`); label pendek di sini hanya untuk filter dan ringkasan.
import { formatRupiah, formatWib } from "../../lib/format";
import type {
  AttributeKey,
  BatchStatus,
  BatchSummary,
  ImportRow,
  Mapping,
  PreviewState,
  PreviousBatch,
  RowPage,
  RowStatus,
  SourceCell,
} from "./types";

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export const ATTRIBUTE_KEYS: AttributeKey[] = [
  "no",
  "owner_name",
  "nik",
  "address",
  "village",
  "district",
  "business_type",
  "nib",
  "capital",
  "phone",
  "note",
];

export const ATTRIBUTE_LABELS: Record<AttributeKey, string> = {
  no: "No",
  owner_name: "Nama Pengusaha",
  nik: "NIK",
  address: "Alamat",
  village: "Desa",
  district: "Kecamatan",
  business_type: "Jenis Usaha",
  nib: "NIB",
  capital: "Jumlah Modal Usaha",
  phone: "No. Telpon",
  note: "Keterangan",
};

const EXTRA_FIELD_LABELS: Record<string, string> = {
  duplicate: "Duplikat",
};

export function attributeLabel(field: string): string {
  return ATTRIBUTE_LABELS[field as AttributeKey] ?? EXTRA_FIELD_LABELS[field] ?? field;
}

export const ROW_STATUS_LABELS: Record<RowStatus, string> = {
  VALID: "Valid",
  VALID_DENGAN_TEMUAN: "Valid dengan temuan",
  BERMASALAH: "Bermasalah",
  DIKECUALIKAN: "Dikecualikan",
};

export const ROW_STATUSES: RowStatus[] = ["BERMASALAH", "VALID_DENGAN_TEMUAN", "VALID", "DIKECUALIKAN"];

export const BATCH_STATUS_LABELS: Record<BatchStatus, string> = {
  UNGGAHAN: "Diunggah",
  PRATINJAU: "Pratinjau",
  DIKONFIRMASI: "Dikonfirmasi",
  DIBATALKAN: "Dibatalkan",
};

const FINDING_LABELS: Record<string, string> = {
  WILAYAH_TIDAK_DITEMUKAN: "Wilayah tidak ditemukan",
  WILAYAH_TIDAK_COCOK: "Desa tidak cocok dengan kecamatan",
  MODAL_AMBIGU: "Modal ambigu",
  MODAL_NEGATIF: "Modal negatif",
  MODAL_BUKAN_ANGKA: "Modal bukan angka",
  RUMUS_TANPA_NILAI: "Rumus tanpa nilai",
  NAMA_DAN_JENIS_KOSONG: "Nama dan jenis usaha kosong",
  DUPLIKAT_BELUM_DIPUTUSKAN: "Kemungkinan duplikat",
  ATRIBUT_KOSONG: "Kosong di sumber",
  ATRIBUT_TIDAK_ADA_DI_SUMBER: "Tidak ada di sumber",
  FORMAT_TIDAK_VALID: "Format tidak valid",
  FORMAT_TIDAK_VALID_ANGKA_EXCEL: "Tersimpan sebagai angka Excel",
  TEKS_TERLALU_PANJANG: "Teks terlalu panjang",
  MODAL_DINORMALISASI: "Modal dinormalisasi",
  MODAL_DIKOSONGKAN_STAF: "Modal dikosongkan staf",
  WILAYAH_DIKOREKSI: "Desa dikoreksi staf",
  MODAL_DIKOREKSI: "Modal dikoreksi staf",
  DUPLIKAT_DIIMPOR_TERPISAH: "Duplikat diimpor terpisah",
};

export function findingLabel(code: string): string {
  return FINDING_LABELS[code] ?? code;
}

export const REJECT_REASON_LABELS: Record<string, string> = {
  BUKAN_XLSX: "Berkas bukan berkas Excel .xlsx.",
  RUSAK: "Berkas rusak atau tidak lengkap.",
  TERLINDUNGI_ATAU_XLS:
    "Berkas terlindungi kata sandi atau berformat .xls lama. Simpan ulang sebagai .xlsx tanpa kata sandi.",
  TIDAK_AMAN: "Struktur berkas tidak aman untuk dibaca.",
  TANPA_DATA: "Tidak ada sheet yang berisi data.",
  TERLALU_BANYAK_BARIS: "Sheet berisi lebih dari 5.000 baris. Pecah berkas menjadi beberapa bagian.",
};

export function rejectReasonLabel(reason: string | undefined): string {
  return (reason && REJECT_REASON_LABELS[reason]) || "Berkas tidak dapat diimpor.";
}

export function formatCell(cell: SourceCell | undefined | null): string {
  if (!cell) return "—";
  if (cell.t === "f" && cell.v === null) return "(rumus tanpa nilai)";
  return cell.v ?? "—";
}

export function sourceValue(row: Pick<ImportRow, "source">, mapping: Mapping, attribute: string): string {
  const column = mapping[attribute as AttributeKey];
  return column ? formatCell(row.source[column]) : "—";
}

/** Hasil normalisasi modal di samping nilai sumber, hanya untuk temuan `MODAL_DINORMALISASI` (T083, US4-1). */
export function capitalResultText(row: Pick<ImportRow, "findings" | "mapped">): string {
  if (!row.findings.some((f) => f.code === "MODAL_DINORMALISASI")) return "";
  const amount = row.mapped.capital_idr;
  return typeof amount === "number" ? `Hasil: ${formatRupiah(amount)}` : "";
}

export function isTooLarge(size: number): boolean {
  return size > MAX_UPLOAD_BYTES;
}

export function formatFileSize(bytes: number): string {
  const format = (value: number) => value.toLocaleString("id-ID", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  if (bytes >= 1024 * 1024) return `${format(bytes / (1024 * 1024))} MB`;
  return `${format(bytes / 1024)} KB`;
}

const SUMMARY_LABELS: [keyof BatchSummary, string][] = [
  ["valid", "Valid"],
  ["valid_with_findings", "Valid dengan temuan"],
  ["problem", "Bermasalah"],
  ["excluded", "Dikecualikan"],
  ["skipped_blank", "Baris kosong dilewati"],
];

export function summaryItems(summary: Partial<BatchSummary>): { key: keyof BatchSummary; label: string; count: number }[] {
  return SUMMARY_LABELS.map(([key, label]) => ({ key, label, count: summary[key] ?? 0 }));
}

// --- Parser respons (pemeriksaan bentuk minimum) -----------------------------------------------

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail(what: string): never {
  throw new Error(`Respons ${what} tidak sesuai bentuk yang diharapkan.`);
}

function checkRow(value: unknown): ImportRow {
  if (
    !isObject(value) ||
    typeof value.row_number !== "number" ||
    typeof value.status !== "string" ||
    !isObject(value.source) ||
    !Array.isArray(value.findings) ||
    !Array.isArray(value.corrections)
  ) {
    fail("baris impor");
  }
  return value as unknown as ImportRow;
}

/** Pemberitahuan setelah pemetaan diubah (KT-87 revisi): koreksi dibatalkan dan koreksi usang. */
export function mappingChangeNotices(counts: { stale_corrections: number; cancelled_corrections: number }): string[] {
  const notices: string[] = [];
  if (counts.cancelled_corrections > 0) {
    notices.push(
      `${counts.cancelled_corrections} koreksi dibatalkan karena pemetaan atributnya dipindah ke kolom sumber lain. Periksa ulang baris terkait.`,
    );
  }
  if (counts.stale_corrections > 0) {
    notices.push(`${counts.stale_corrections} koreksi ditandai usang karena atributnya tidak lagi dipetakan.`);
  }
  return notices;
}

export function parseRowPage(value: unknown): RowPage {
  if (!isObject(value) || !Array.isArray(value.items) || typeof value.total !== "number") fail("halaman baris");
  return { ...(value as unknown as RowPage), items: value.items.map(checkRow) };
}

export function parsePreviewState(value: unknown): PreviewState {
  if (!isObject(value) || typeof value.stale_corrections !== "number" || !isObject(value.batch)) fail("pratinjau");
  const batch = value.batch;
  if (typeof batch.id !== "string" || typeof batch.status !== "string" || !isObject(batch.summary)) {
    fail("pratinjau");
  }
  return value as unknown as PreviewState;
}

// --- Impor ulang (T059, T061; contracts 002 §1, §2) ---------------------------------------------

export type ReimportReason = "IMPOR_SEBELUMNYA_KELIRU" | "DIMINTA_DINAS";
export const REIMPORT_REASONS: ReimportReason[] = ["IMPOR_SEBELUMNYA_KELIRU", "DIMINTA_DINAS"];
export const REIMPORT_REASON_LABELS: Record<ReimportReason, string> = {
  IMPOR_SEBELUMNYA_KELIRU: "Impor sebelumnya keliru",
  DIMINTA_DINAS: "Diminta dinas",
};

export function reimportWarningText(previous: PreviousBatch): string {
  return `Berkas dan sheet ini sudah diimpor pada ${formatWib(previous.committed_at)} oleh ${previous.committed_by.display_name}; ${previous.created_count} usaha tercipta.`;
}

/** `previous_batch` dari rincian galat 409; null bila bentuknya tidak sesuai. */
export function parsePreviousBatch(value: unknown): PreviousBatch | null {
  if (
    !isObject(value) ||
    typeof value.id !== "string" ||
    typeof value.committed_at !== "string" ||
    typeof value.created_count !== "number" ||
    !isObject(value.committed_by) ||
    typeof value.committed_by.display_name !== "string"
  ) {
    return null;
  }
  return value as unknown as PreviousBatch;
}

// --- Kejadian batch (T064) ----------------------------------------------------------------------

const EVENT_COUNT_LABELS: Record<string, string> = {
  rows_imported: "diimpor",
  rows_excluded: "dikecualikan",
  rows_with_findings: "dengan temuan",
  rows_problem: "bermasalah",
};

/** Hitungan kejadian audit batch; hanya angka, tanpa nilai sel. */
export function eventCountsText(counts: Record<string, number>): string {
  return Object.entries(counts)
    .map(([key, count]) => (EVENT_COUNT_LABELS[key] ? `${count} ${EVENT_COUNT_LABELS[key]}` : `${key}: ${count}`))
    .join(", ");
}
