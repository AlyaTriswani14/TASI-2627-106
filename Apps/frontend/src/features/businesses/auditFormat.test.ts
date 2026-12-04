import { describe, expect, it } from "vitest";
import { formatAuditValue, formatRevisionStep, isMaskedChange } from "./auditFormat";
import { formatMatchReasons, type FormOptions } from "./types";

const SAMPLE_OPTIONS: FormOptions = {
  status: "contoh",
  required_submit_fields: ["owner_name"],
  required_status: "sementara",
  annual_sales_bands: [{ code: "S1", label: "Kurang dari Rp25 juta per tahun" }],
  marketing_channels: [
    { code: "LANGSUNG", label: "Penjualan langsung" },
    { code: "PASAR", label: "Pasar" },
  ],
  training_history: [{ code: "KEUANGAN", label: "Pelatihan keuangan" }],
  operational_statuses: [{ code: "AKTIF", label: "Aktif" }],
  change_reasons: [{ code: "KOREKSI_ISIAN", label: "Koreksi isian" }],
  status_change_reasons: [{ code: "KOREKSI_STATUS", label: "Koreksi status" }],
};

describe("auditFormat", () => {
  it("mengenali perubahan identitas dan teks disamarkan", () => {
    expect(isMaskedChange({ field: "nik", field_label: "NIK", identity: true })).toBe(true);
    expect(isMaskedChange({ field: "business_name", field_label: "Nama usaha", redacted: true })).toBe(
      true,
    );
    expect(
      isMaskedChange({ field: "capital_idr", field_label: "Modal", old: 1000000, new: 2500000 }),
    ).toBe(false);
  });

  it("memformat nilai allowlist dalam Bahasa Indonesia", () => {
    expect(formatAuditValue("capital_idr", 2_500_000, SAMPLE_OPTIONS)).toBe("Rp 2.500.000");
    expect(formatAuditValue("years_operating", 3, SAMPLE_OPTIONS)).toBe("3 tahun");
    expect(formatAuditValue("has_nib", true, SAMPLE_OPTIONS)).toBe("Ya");
    expect(formatAuditValue("has_pirt", false, SAMPLE_OPTIONS)).toBe("Tidak");
    expect(formatAuditValue("has_halal", null, SAMPLE_OPTIONS)).toBe("—");
    expect(formatAuditValue("operational_status", "BERHENTI", SAMPLE_OPTIONS)).toBe("Berhenti");
    expect(formatAuditValue("data_origin", "DATA_AWAL_SINTETIS", SAMPLE_OPTIONS)).toBe(
      "Data awal sintetis",
    );
    expect(formatAuditValue("annual_sales_band", "S1", SAMPLE_OPTIONS)).toBe(
      "Kurang dari Rp25 juta per tahun",
    );
    expect(formatAuditValue("marketing_channels", ["LANGSUNG", "PASAR"], SAMPLE_OPTIONS)).toBe(
      "Penjualan langsung, Pasar",
    );
    expect(formatAuditValue("marketing_channels", [], SAMPLE_OPTIONS)).toBe("—");
  });

  it("memformat langkah revisi", () => {
    expect(formatRevisionStep(null, 1)).toBe("Revisi 1");
    expect(formatRevisionStep(1, 2)).toBe("Revisi 1 → 2");
  });

  it("memformat alasan kecocokan duplikat", () => {
    expect(formatMatchReasons(["NIK_SAMA"])).toBe("NIK sama");
    expect(formatMatchReasons(["NIK_SAMA", "NAMA_SAMA"])).toBe("NIK sama, Nama sama");
  });
});
