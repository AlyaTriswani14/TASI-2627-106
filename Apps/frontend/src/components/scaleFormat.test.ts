// Format skala usaha per kriteria (T092; US5-5, US5-7, FR-025, FR-028). Data uji sintetis.
import { describe, expect, it } from "vitest";
import {
  SCALE_EXAMPLE_LABEL,
  scaleCompactText,
  scaleCriterionText,
  scalePreviewQuery,
  scaleRuleText,
  scaleSummaryLines,
  type ScaleResult,
} from "./scaleFormat";

const NOTE =
  "PP 7/2021 Pasal 35 ayat (3) mengecualikan tanah dan bangunan tempat usaha dari modal; modal yang tercatat belum dipastikan mengikuti ketentuan itu.";

const SCALE: ScaleResult = {
  by_capital: { value: "MIKRO", label: "Usaha Mikro", reason: null, reason_label: null },
  by_sales: {
    value: "BELUM_DAPAT_DITENTUKAN",
    label: "Belum dapat ditentukan",
    reason: "KISARAN_MELINTASI_BATAS",
    reason_label: "Kisaran penjualan melintasi batas",
  },
  rule_version: "pp7-2021-v1",
  rule_is_example: true,
  single_policy_status: "BELUM_AKTIF",
  note: NOTE,
  computed_at: "2026-12-09T03:00:00Z",
};

describe("scaleFormat", () => {
  it("menampilkan dua kriteria terpisah tanpa skala tunggal (US5-5)", () => {
    const lines = scaleSummaryLines(SCALE);
    expect(lines).toEqual([
      { label: "Menurut modal", text: "Usaha Mikro" },
      {
        label: "Menurut penjualan tahunan",
        text: "Belum dapat ditentukan (kisaran penjualan melintasi batas)",
      },
    ]);
  });

  it("alasan hanya muncul bila belum dapat ditentukan", () => {
    expect(scaleCriterionText(SCALE.by_capital)).toBe("Usaha Mikro");
    expect(
      scaleCriterionText({
        value: "BELUM_DAPAT_DITENTUKAN",
        label: "Belum dapat ditentukan",
        reason: "MODAL_KOSONG",
        reason_label: "Data modal belum tersedia",
      }),
    ).toBe("Belum dapat ditentukan (data modal belum tersedia)");
  });

  it("menyebut versi aturan dan label contoh (US5-7)", () => {
    expect(scaleRuleText(SCALE)).toBe(`Aturan pp7-2021-v1 (${SCALE_EXAMPLE_LABEL})`);
    expect(SCALE_EXAMPLE_LABEL).toBe("contoh, menunggu konfirmasi dinas");
    expect(scaleRuleText({ ...SCALE, rule_is_example: false })).toBe("Aturan pp7-2021-v1");
  });

  it("mode ringkas untuk daftar tetap memisahkan modal dan penjualan", () => {
    expect(scaleCompactText(SCALE)).toBe("Modal: Usaha Mikro · Penjualan: belum dapat ditentukan");
    expect(scaleCompactText(null)).toBe("Belum dihitung");
  });

  it("query pratinjau hanya memuat nilai yang diisi", () => {
    expect(scalePreviewQuery(300000000, "S4")).toBe("capital_idr=300000000&annual_sales_band=S4");
    expect(scalePreviewQuery(null, "")).toBe("");
    expect(scalePreviewQuery(0, null)).toBe("capital_idr=0");
  });
});
