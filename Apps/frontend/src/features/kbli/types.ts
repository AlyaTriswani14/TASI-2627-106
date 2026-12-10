// Tipe respons referensi KBLI 2025 (fitur 003; contracts 003 §2.1–§2.4).

export type KbliLevel = "KATEGORI" | "GOLONGAN_POKOK" | "GOLONGAN" | "SUBGOLONGAN" | "KELOMPOK";
export type KbliLevelFilter = "SEMUA" | KbliLevel;
export type KbliMatch = "KODE_PERSIS" | "AWALAN_KODE" | "JUDUL" | "URAIAN";
export type PdfMatchStatus = "BELUM_DICOCOKKAN" | "DICOCOKKAN";

export interface KbliVersionBrief {
  version_label: string;
  publication: string;
  pdf_match_status: PdfMatchStatus;
}

export interface KbliCategory {
  code: string;
  title: string;
  major_group_count: number;
}

export interface KbliCategories {
  version: KbliVersionBrief;
  items: KbliCategory[];
}

export interface KbliSearchItem {
  level: KbliLevel;
  code: string;
  title: string;
  /** null bila tanpa kata kunci (daftar per tingkat berurutan kode). */
  match: KbliMatch | null;
  snippet: string;
}

export interface KbliSearchPage {
  items: KbliSearchItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface KbliEntry {
  level: KbliLevel;
  code: string;
  title: string;
  description: string;
  book_page: string;
  pdf_page: string;
}

export interface KbliNode {
  level: KbliLevel;
  code: string;
  title: string;
  current?: boolean;
}

export interface KbliDetail {
  entry: KbliEntry;
  path: KbliNode[];
  children: KbliNode[];
  version: KbliVersionBrief;
}
