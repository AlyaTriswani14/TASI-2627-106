import { describe, expect, it } from "vitest";
import { canAccessImports, importDetailVisibility } from "./importVisibility";

describe("canAccessImports (T100)", () => {
  it("hanya staf dinas", () => {
    expect(canAccessImports("STAF_DINAS")).toBe(true);
    expect(canAccessImports("OPERATOR_DESA")).toBe(false);
    expect(canAccessImports("PIMPINAN")).toBe(false);
    expect(canAccessImports(null)).toBe(false);
    expect(canAccessImports(undefined)).toBe(false);
  });
});

describe("importDetailVisibility (T101)", () => {
  it("operator desa tidak meminta import-source dan tidak melihat rincian batch", () => {
    expect(importDetailVisibility("OPERATOR_DESA", true)).toEqual({
      showBatchDetails: false,
      loadImportSource: false,
      showCapitalSourceText: false,
    });
  });

  it("pimpinan dan sesi belum siap juga tanpa rincian", () => {
    for (const role of ["PIMPINAN", null, undefined] as const) {
      const v = importDetailVisibility(role, true);
      expect(v.loadImportSource).toBe(false);
      expect(v.showBatchDetails).toBe(false);
      expect(v.showCapitalSourceText).toBe(false);
    }
  });

  it("staf melihat rincian batch dan nilai sumber untuk usaha impor", () => {
    expect(importDetailVisibility("STAF_DINAS", true)).toEqual({
      showBatchDetails: true,
      loadImportSource: true,
      showCapitalSourceText: true,
    });
  });

  it("usaha isian formulir tidak meminta import-source, termasuk untuk staf", () => {
    const v = importDetailVisibility("STAF_DINAS", false);
    expect(v.loadImportSource).toBe(false);
    expect(v.showBatchDetails).toBe(false);
  });
});
