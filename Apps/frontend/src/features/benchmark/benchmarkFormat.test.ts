import { describe, expect, it } from "vitest";
import {
  RUN_STATUS_LABELS,
  SIMULATION_LABEL,
  buildConfigKey,
  formatMetric,
  formatTokenSummary,
  runSubmissionNotice,
  selectionRuleText,
  simulationBannerText,
} from "./benchmarkFormat";

describe("benchmarkFormat (T099)", () => {
  it("memetakan label status run dalam Bahasa Indonesia", () => {
    expect(RUN_STATUS_LABELS).toEqual({
      ANTRE: "Antre",
      BERJALAN: "Berjalan",
      SELESAI: "Selesai",
      GAGAL: "Gagal",
      DITOLAK: "Ditolak",
    });
  });

  it("memformat metrik angka menjadi persen dan label kosong menjadi belum tersedia", () => {
    expect(formatMetric({ value: 0.875, n: 96 })).toBe("87,5% (n = 96)");
    const noLabel = formatMetric({ status: "LABEL_BELUM_TERSEDIA", n: 0 });
    expect(noLabel.toLowerCase()).toContain("belum tersedia");
    expect(noLabel).toContain("n = 0");
    expect(noLabel).not.toMatch(/\b0%/);

    const unavail = formatMetric({ status: "BELUM_TERSEDIA", n: 0 });
    expect(unavail.toLowerCase()).toContain("belum tersedia");
    expect(unavail).toContain("n = 0");
    expect(unavail).not.toMatch(/\b0%/);
  });

  it("selalu menampilkan label simulasi bila is_simulated benar", () => {
    expect(simulationBannerText(true, null)).toBe(SIMULATION_LABEL);
    expect(simulationBannerText(true, "simulasi/sintetis — bukan hasil penelitian")).toBe(
      "simulasi/sintetis — bukan hasil penelitian",
    );
    expect(simulationBannerText(false, null)).toBeNull();
  });

  it("aturan seleksi tidak memakai kata pemenang", () => {
    const text = selectionRuleText({
      text: "k terkecil dengan Recall@k golongan pokok ≥ 0,90",
      marked: [],
      none_met: true,
    });
    expect(text.toLowerCase()).not.toContain("pemenang");
    expect(text.toLowerCase()).toContain("tidak ada yang memenuhi");
  });

  it("membentuk config_key konsisten dengan backend", () => {
    expect(buildConfigKey("B1", null, null)).toBe("B1");
    expect(buildConfigKey("P1", 10, "RRF")).toBe("P1|k=10|RRF");
    expect(buildConfigKey("B0", 5, "LINEAR")).toBe("B0|k=5|LINEAR");
  });

  it("memformat ringkasan token lengkap dan alasan token tidak dihitung", () => {
    expect(formatTokenSummary({ in: 1200, out: 340, null_reason: null })).toBe("1200 / 340");
    expect(
      formatTokenSummary({ in: null, out: null, null_reason: "pemanggilan timeout" }),
    ).toBe("Total tidak dihitung (pemanggilan timeout)");
  });

  it("membentuk umpan balik penolakan awal DITOLAK dan status ANTRE", () => {
    const rejected = runSubmissionNotice({
      id: "run-123",
      status: "DITOLAK",
      rejection_reasons: [
        {
          code: "GLOSARIUM_MENUNGGU_DOKUMEN_DINAS",
          message: "Glosarium P2a masih kosong.",
        },
      ],
    });
    expect(rejected.kind).toBe("error");
    expect(rejected.reasons[0].code).toBe("GLOSARIUM_MENUNGGU_DOKUMEN_DINAS");
    expect(rejected.linkTo).toBe("/benchmark/run-123");

    const queued = runSubmissionNotice({
      id: "run-456",
      status: "ANTRE",
      rejection_reasons: [],
    });
    expect(queued.kind).toBe("success");
    expect(queued.title).toContain("Antre");
    expect(queued.linkTo).toBe("/benchmark/run-456");
  });
});
