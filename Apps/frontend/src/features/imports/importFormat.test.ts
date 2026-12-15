// Label dan parser impor (T046; contracts 002 §2–§3.1). Data uji sintetis.
import { describe, expect, it } from "vitest";
import { formatWib } from "../../lib/format";
import {
  ATTRIBUTE_KEYS,
  ATTRIBUTE_LABELS,
  attributeLabel,
  BATCH_STATUS_LABELS,
  MAX_UPLOAD_BYTES,
  REJECT_REASON_LABELS,
  ROW_STATUS_LABELS,
  findingLabel,
  formatCell,
  formatFileSize,
  isTooLarge,
  mappingChangeNotices,
  parsePreviousBatch,
  REIMPORT_REASON_LABELS,
  REIMPORT_REASONS,
  reimportWarningText,
  eventCountsText,
  capitalResultText,
  parsePreviewState,
  parseRowPage,
  rejectReasonLabel,
  sourceValue,
  summaryItems,
} from "./importFormat";

const ROW = {
  row_number: 6,
  status: "BERMASALAH",
  source: { E: { t: "s", v: "Sintong Marnipi" }, I: { t: "f", v: null }, C: { t: "n", v: "999" } },
  mapped: { village_code: null },
  findings: [
    {
      field: "village",
      code: "WILAYAH_TIDAK_COCOK",
      severity: "MASALAH",
      message: "Desa tidak berada di kecamatan yang tertulis.",
    },
  ],
  corrections: [],
  duplicate_matches: [],
  duplicate_decision: null,
};

const BATCH = {
  id: "00000000-0000-4000-8000-000000000001",
  status: "PRATINJAU",
  file_name: "contoh.xlsx",
  file_sha256: "a".repeat(64),
  file_size: 18234,
  sheets: [{ name: "Data", hidden: false, row_count: 22, previously_imported: null }],
  sheet_name: "Data",
  header_row: 3,
  mapping: { village: "E", district: "F" },
  summary: { valid: 1, valid_with_findings: 5, problem: 13, excluded: 0, skipped_blank: 1 },
  previous_batch: null,
  reimport_reason: null,
  uploaded_by: { id: "u", display_name: "Staf Contoh" },
  uploaded_at: "2026-12-05T01:00:00Z",
  committed_by: null,
  committed_at: null,
  created_count: null,
  capital_rule_version: "modal-v1",
  synonyms_version: "contoh-2026-12",
};

describe("label impor", () => {
  it("memiliki label untuk sebelas atribut acuan dan setiap status", () => {
    expect(ATTRIBUTE_KEYS).toHaveLength(11);
    for (const key of ATTRIBUTE_KEYS) expect(ATTRIBUTE_LABELS[key]).toBeTruthy();
    expect(ATTRIBUTE_LABELS.capital).toBe("Jumlah Modal Usaha");
    expect(attributeLabel("duplicate")).toBe("Duplikat");
    expect(ROW_STATUS_LABELS.VALID_DENGAN_TEMUAN).toBe("Valid dengan temuan");
    expect(ROW_STATUS_LABELS.BERMASALAH).toBe("Bermasalah");
    expect(BATCH_STATUS_LABELS.DIKONFIRMASI).toBe("Dikonfirmasi");
  });

  it("memberi label kode temuan dan alasan tolak, dengan cadangan untuk kode baru", () => {
    expect(findingLabel("MODAL_AMBIGU")).toBe("Modal ambigu");
    expect(findingLabel("KODE_BARU")).toBe("KODE_BARU");
    expect(Object.keys(REJECT_REASON_LABELS)).toHaveLength(6);
    expect(rejectReasonLabel("TERLALU_BANYAK_BARIS")).toMatch(/5\.000 baris/);
    expect(rejectReasonLabel("TIDAK_DIKENAL")).toBe("Berkas tidak dapat diimpor.");
  });
});

describe("sel sumber", () => {
  it("menampilkan nilai sel apa adanya", () => {
    expect(formatCell({ t: "s", v: "Sintong Marnipi" })).toBe("Sintong Marnipi");
    expect(formatCell({ t: "n", v: "999010101910002" })).toBe("999010101910002");
    expect(formatCell({ t: "f", v: null })).toBe("(rumus tanpa nilai)");
    expect(formatCell(undefined)).toBe("—");
  });

  it("mengambil nilai sumber atribut lewat pemetaan", () => {
    expect(sourceValue(ROW, { village: "E", capital: "I" }, "village")).toBe("Sintong Marnipi");
    expect(sourceValue(ROW, { village: "E", capital: "I" }, "capital")).toBe("(rumus tanpa nilai)");
    expect(sourceValue(ROW, { village: "E" }, "phone")).toBe("—");
  });
});

describe("ukuran berkas", () => {
  it("memeriksa batas 10 MB sebelum kirim", () => {
    expect(MAX_UPLOAD_BYTES).toBe(10 * 1024 * 1024);
    expect(isTooLarge(MAX_UPLOAD_BYTES)).toBe(false);
    expect(isTooLarge(MAX_UPLOAD_BYTES + 1)).toBe(true);
    expect(formatFileSize(18234)).toBe("17,8 KB");
    expect(formatFileSize(3 * 1024 * 1024)).toBe("3,0 MB");
  });
});

describe("parser respons", () => {
  it("membaca halaman baris dan menolak bentuk yang salah", () => {
    const page = parseRowPage({ items: [ROW], page: 1, page_size: 50, total: 1 });
    expect(page.items[0].row_number).toBe(6);
    expect(page.items[0].findings[0].message).toMatch(/kecamatan/);
    expect(() => parseRowPage({ items: "x" })).toThrow();
    expect(() => parseRowPage({ items: [{ row_number: "6" }], page: 1, page_size: 50, total: 1 })).toThrow();
  });

  it("membaca pratinjau beserta ringkasan per status", () => {
    const state = parsePreviewState({ batch: BATCH, stale_corrections: 2 });
    expect(state.stale_corrections).toBe(2);
    expect(summaryItems(state.batch.summary)).toEqual([
      { key: "valid", label: "Valid", count: 1 },
      { key: "valid_with_findings", label: "Valid dengan temuan", count: 5 },
      { key: "problem", label: "Bermasalah", count: 13 },
      { key: "excluded", label: "Dikecualikan", count: 0 },
      { key: "skipped_blank", label: "Baris kosong dilewati", count: 1 },
    ]);
    expect(() => parsePreviewState({ batch: { ...BATCH, summary: null }, stale_corrections: 0 })).toThrow();
  });
});

describe("pemberitahuan perubahan pemetaan (KT-87 revisi)", () => {
  it("menyebut jumlah koreksi yang dibatalkan dan yang usang", () => {
    expect(mappingChangeNotices({ stale_corrections: 0, cancelled_corrections: 0 })).toEqual([]);
    expect(mappingChangeNotices({ stale_corrections: 0, cancelled_corrections: 3 })).toEqual([
      "3 koreksi dibatalkan karena pemetaan atributnya dipindah ke kolom sumber lain. Periksa ulang baris terkait.",
    ]);
    expect(mappingChangeNotices({ stale_corrections: 1, cancelled_corrections: 2 })).toEqual([
      "2 koreksi dibatalkan karena pemetaan atributnya dipindah ke kolom sumber lain. Periksa ulang baris terkait.",
      "1 koreksi ditandai usang karena atributnya tidak lagi dipetakan.",
    ]);
  });
});

describe("peringatan impor ulang (T061)", () => {
  const previous = {
    id: "00000000-0000-4000-8000-000000000009",
    committed_at: "2026-12-01T01:00:00Z",
    committed_by: { display_name: "Staf Contoh Dinas" },
    created_count: 17,
  };

  it("menyebut tanggal, pengimpor, dan jumlah usaha batch sebelumnya", () => {
    expect(reimportWarningText(previous)).toBe(
      `Berkas dan sheet ini sudah diimpor pada ${formatWib(previous.committed_at)} oleh Staf Contoh Dinas; 17 usaha tercipta.`,
    );
  });

  it("membaca batch sebelumnya dari rincian galat dan menolak bentuk lain", () => {
    expect(parsePreviousBatch(previous)).toEqual(previous);
    expect(parsePreviousBatch(undefined)).toBeNull();
    expect(parsePreviousBatch({ id: 1 })).toBeNull();
    expect(parsePreviousBatch({ ...previous, created_count: "17" })).toBeNull();
  });

  it("alasan kelanjutan berasal dari daftar tertutup berlabel", () => {
    expect(REIMPORT_REASONS).toEqual(["IMPOR_SEBELUMNYA_KELIRU", "DIMINTA_DINAS"]);
    expect(REIMPORT_REASON_LABELS.IMPOR_SEBELUMNYA_KELIRU).toBe("Impor sebelumnya keliru");
    expect(REIMPORT_REASON_LABELS.DIMINTA_DINAS).toBe("Diminta dinas");
  });
});

describe("kejadian batch (T064)", () => {
  it("menampilkan hitungan saja, berurutan dan berlabel", () => {
    expect(eventCountsText({})).toBe("");
    expect(
      eventCountsText({ rows_imported: 17, rows_excluded: 2, rows_with_findings: 9, rows_problem: 0 }),
    ).toBe("17 diimpor, 2 dikecualikan, 9 dengan temuan, 0 bermasalah");
    expect(eventCountsText({ lainnya: 3 })).toBe("lainnya: 3");
  });
});

describe("capitalResultText (T083, US4-1)", () => {
  const findings = (code: string) => [{ field: "capital", code, severity: "TEMUAN" as const, message: "m" }];

  it("menampilkan hasil normalisasi hanya untuk temuan MODAL_DINORMALISASI", () => {
    expect(
      capitalResultText({ findings: findings("MODAL_DINORMALISASI"), mapped: { capital_idr: 2_500_000 } }),
    ).toBe(`Hasil: Rp ${(2_500_000).toLocaleString("id-ID")}`);
  });

  it("kosong bila sel angka bulat (tanpa temuan) atau nilai hasil tidak ada", () => {
    expect(capitalResultText({ findings: [], mapped: { capital_idr: 2_500_000 } })).toBe("");
    expect(capitalResultText({ findings: findings("MODAL_AMBIGU"), mapped: { capital_idr: null } })).toBe("");
    expect(capitalResultText({ findings: findings("MODAL_DINORMALISASI"), mapped: {} })).toBe("");
  });
});
