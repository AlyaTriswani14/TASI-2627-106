import { describe, expect, it } from "vitest";
import { navItemsFor } from "./navItems";

const labels = (role: Parameters<typeof navItemsFor>[0]) => navItemsFor(role).map((i) => i.label);

describe("navItemsFor (T053, KT-131)", () => {
  it("operator: Data usaha dan KBLI 2025", () => {
    expect(navItemsFor("OPERATOR_DESA")).toEqual([
      { to: "/umkm", label: "Data usaha" },
      { to: "/referensi/kbli", label: "KBLI 2025" },
    ]);
  });

  it("staf: menu lama ditambah KBLI 2025 dan Benchmark", () => {
    expect(navItemsFor("STAF_DINAS")).toEqual([
      { to: "/umkm", label: "Data usaha" },
      { to: "/impor", label: "Impor data" },
      { to: "/duplikat", label: "Duplikat" },
      { to: "/referensi/kbli", label: "KBLI 2025" },
      { to: "/benchmark", label: "Benchmark" },
    ]);
  });

  it("pimpinan: Rekap dan KBLI 2025, tanpa data usaha", () => {
    expect(navItemsFor("PIMPINAN")).toEqual([
      { to: "/rekap", label: "Rekap" },
      { to: "/referensi/kbli", label: "KBLI 2025" },
    ]);
  });

  it("Benchmark tidak muncul untuk operator dan pimpinan", () => {
    expect(labels("OPERATOR_DESA")).not.toContain("Benchmark");
    expect(labels("PIMPINAN")).not.toContain("Benchmark");
  });

  it("tanpa sesi hanya menampilkan tautan publik KBLI 2025", () => {
    expect(navItemsFor(null)).toEqual([{ to: "/referensi/kbli", label: "KBLI 2025" }]);
    expect(navItemsFor(undefined)).toEqual([{ to: "/referensi/kbli", label: "KBLI 2025" }]);
  });
});
