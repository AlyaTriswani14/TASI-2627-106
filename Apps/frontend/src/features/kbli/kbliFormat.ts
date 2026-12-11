// Format tampilan penjelajah KBLI 2025 (fitur 003 T057; R5–R6, FR-013).
import type { KbliLevel, KbliLevelFilter, KbliMatch, PdfMatchStatus } from "./types";

const LEVEL_LABELS: Record<KbliLevel, string> = {
  KATEGORI: "Kategori",
  GOLONGAN_POKOK: "Golongan pokok (2 digit)",
  GOLONGAN: "Golongan (3 digit)",
  SUBGOLONGAN: "Subgolongan (4 digit)",
  KELOMPOK: "Kelompok (5 digit)",
};

export function levelLabel(level: KbliLevel): string {
  return LEVEL_LABELS[level];
}

export const LEVEL_FILTER_OPTIONS: ReadonlyArray<{ value: KbliLevelFilter; label: string }> = [
  { value: "SEMUA", label: "Semua tingkat" },
  ...(Object.keys(LEVEL_LABELS) as KbliLevel[]).map((value) => ({ value, label: LEVEL_LABELS[value] })),
];

export const MATCH_LABELS: Record<KbliMatch, string> = {
  KODE_PERSIS: "Kode persis",
  AWALAN_KODE: "Awalan kode",
  JUDUL: "Cocok di judul",
  URAIAN: "Cocok di uraian",
};

export const PDF_STATUS_LABELS: Record<PdfMatchStatus, string> = {
  BELUM_DICOCOKKAN: "Belum dicocokkan dengan PDF BPS",
  DICOCOKKAN: "Sudah dicocokkan dengan PDF BPS",
};

export const KBLI_SOURCE_LABEL = "KBLI 2025 — Peraturan BPS Nomor 7 Tahun 2025";

/** Sama dengan normalisasi server (R5): huruf kecil, spasi dirapatkan, tanda baca tepi dibuang. */
export function normalizeQuery(raw: string): string {
  return raw
    .normalize("NFKC")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "")
    .trim();
}

/**
 * Kode yang boleh ditulis ke URL `?kode=` (FR-013). Hanya kata kunci berbentuk kode (`^[a-v]$` atau
 * `^\d{1,5}$`); teks bebas mengembalikan null dan hanya disimpan di state komponen.
 */
export function codeFromQuery(raw: string): string | null {
  const q = normalizeQuery(raw);
  if (/^[a-v]$/.test(q)) return q.toUpperCase();
  if (/^\d{1,5}$/.test(q)) return q;
  return null;
}

/** Rujukan halaman buku dan PDF publikasi BPS. */
export function formatPageRef(bookPage: string | number, pdfPage: string | number): string {
  return `Buku hlm. ${bookPage} · PDF hlm. ${pdfPage}`;
}
