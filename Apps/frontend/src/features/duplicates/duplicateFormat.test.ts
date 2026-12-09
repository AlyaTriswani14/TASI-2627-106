// Label dan parser pasangan duplikat (T074; contracts 002 §3.3). Data uji sintetis.
import { describe, expect, it } from "vitest";
import {
  CONTINUE_REASON_LABELS,
  MARKING_STATUSES,
  STAFF_STATUS_LABELS,
  SOURCE_LABELS,
  duplicateMatchText,
  matchReasonsText,
  parsePairPage,
  reasonsForStatus,
} from "./duplicateFormat";

const SUMMARY = {
  id: "00000000-0000-4000-8000-000000000002",
  owner_name: "Pengusaha Contoh 02",
  business_name: null,
  business_type_raw: "kopi bubuk",
  data_origin: "IMPOR",
};
const ITEM = {
  id: "00000000-0000-4000-8000-000000000001",
  source: "IMPOR",
  match_reasons: ["NIK_SAMA"],
  staff_status: "BELUM_DITINJAU",
  staff_status_label: "Belum ditinjau",
  staff_status_version: 0,
  village: { code: "99.99.01.2001", name: "Desa Contoh A", district_code: "99.99.01", district_name: "Kecamatan Contoh Satu" },
  business: SUMMARY,
  candidate: { ...SUMMARY, data_origin: "ISIAN_FORMULIR" },
  created_at: "2026-12-01T00:00:00Z",
};

describe("label status dan alasan penandaan", () => {
  it("status penandaan dan labelnya", () => {
    expect(MARKING_STATUSES).toEqual(["USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"]);
    expect(STAFF_STATUS_LABELS.BELUM_DITINJAU).toBe("Belum ditinjau");
    expect(STAFF_STATUS_LABELS.USAHA_SAMA).toBe("Usaha sama");
  });

  it("alasan mengikuti status (data-model §8)", () => {
    expect(reasonsForStatus("USAHA_SAMA").map((r) => r.code)).toEqual(["NIK_DAN_USAHA_SAMA", "KONFIRMASI_LAPANGAN"]);
    expect(reasonsForStatus("USAHA_BERBEDA").map((r) => r.code)).toEqual([
      "PEMILIK_ATAU_JENIS_BERBEDA",
      "KONFIRMASI_LAPANGAN",
    ]);
    expect(reasonsForStatus("BELUM_PASTI")).toEqual([{ code: "INFORMASI_BELUM_CUKUP", label: "Informasi belum cukup" }]);
  });

  it("sumber, alasan kecocokan, dan alasan impor terpisah", () => {
    expect(SOURCE_LABELS.FORMULIR).toBe("Formulir operator");
    expect(SOURCE_LABELS.IMPOR).toBe("Impor staf");
    expect(matchReasonsText(["NIK_SAMA", "NAMA_JENIS_SAMA"])).toBe("NIK sama, nama pengusaha dan jenis usaha sama");
    expect(CONTINUE_REASON_LABELS.PERLU_PENINJAUAN_STAF).toBe("Perlu peninjauan staf");
  });

  it("kandidat pada baris pratinjau", () => {
    expect(duplicateMatchText({ kind: "BARIS", ref: 4, reasons: ["NIK_SAMA"] })).toBe("Baris 4 dalam berkas: NIK sama");
    expect(duplicateMatchText({ kind: "USAHA", ref: "abc", reasons: ["NAMA_JENIS_SAMA"] })).toBe(
      "Usaha yang sudah terdata: nama pengusaha dan jenis usaha sama",
    );
  });
});

describe("parser antrean", () => {
  it("membaca halaman dan menolak bentuk salah", () => {
    expect(parsePairPage({ items: [ITEM], page: 1, page_size: 20, total: 1 }).items[0].village.name).toBe("Desa Contoh A");
    expect(() => parsePairPage({ items: [{ id: 1 }], page: 1, page_size: 20, total: 1 })).toThrow();
    expect(() => parsePairPage({ items: "x" })).toThrow();
  });
});
