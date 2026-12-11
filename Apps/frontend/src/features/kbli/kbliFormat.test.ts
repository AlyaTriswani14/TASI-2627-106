import { describe, expect, it } from "vitest";
import {
  LEVEL_FILTER_OPTIONS,
  codeFromQuery,
  formatPageRef,
  levelLabel,
  normalizeQuery,
} from "./kbliFormat";

describe("levelLabel (T052)", () => {
  it("label tingkat Bahasa Indonesia", () => {
    expect(levelLabel("KATEGORI")).toBe("Kategori");
    expect(levelLabel("GOLONGAN_POKOK")).toBe("Golongan pokok (2 digit)");
    expect(levelLabel("GOLONGAN")).toBe("Golongan (3 digit)");
    expect(levelLabel("SUBGOLONGAN")).toBe("Subgolongan (4 digit)");
    expect(levelLabel("KELOMPOK")).toBe("Kelompok (5 digit)");
  });

  it("filter tingkat berisi enam nilai dengan SEMUA sebagai bawaan", () => {
    expect(LEVEL_FILTER_OPTIONS.map((o) => o.value)).toEqual([
      "SEMUA",
      "KATEGORI",
      "GOLONGAN_POKOK",
      "GOLONGAN",
      "SUBGOLONGAN",
      "KELOMPOK",
    ]);
    expect(LEVEL_FILTER_OPTIONS[0].label).toBe("Semua tingkat");
  });
});

describe("normalizeQuery (T052)", () => {
  it("merapatkan spasi dan membuang tanda baca tepi", () => {
    expect(normalizeQuery("  ...Keripik   Pisang!! ")).toBe("keripik pisang");
    expect(normalizeQuery("   ")).toBe("");
  });
});

describe("codeFromQuery (T052, FR-013)", () => {
  it("kata kunci berbentuk kode boleh ditulis ke URL ?kode=", () => {
    expect(codeFromQuery("10794")).toBe("10794");
    expect(codeFromQuery(" 011 ")).toBe("011");
    expect(codeFromQuery("1")).toBe("1");
    expect(codeFromQuery("c")).toBe("C");
    expect(codeFromQuery("V")).toBe("V");
    expect(codeFromQuery("(C)")).toBe("C");
  });

  it("teks bebas tidak pernah ditulis ke URL", () => {
    expect(codeFromQuery("keripik")).toBeNull();
    expect(codeFromQuery("W")).toBeNull();
    expect(codeFromQuery("107945")).toBeNull();
    expect(codeFromQuery("10 794")).toBeNull();
    expect(codeFromQuery("Ibu Contoh 0812")).toBeNull();
    expect(codeFromQuery("")).toBeNull();
  });
});

describe("formatPageRef (T052)", () => {
  it("rujukan halaman buku dan PDF BPS", () => {
    expect(formatPageRef("512", "528")).toBe("Buku hlm. 512 · PDF hlm. 528");
    expect(formatPageRef(12, 28)).toBe("Buku hlm. 12 · PDF hlm. 28");
  });
});
