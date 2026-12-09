// Panel "Nilai sumber impor" (T063; US2-1). Data uji sintetis.
import { describe, expect, it } from "vitest";
import { formatRupiah } from "../../lib/format";
import { importSourceRows, type ImportSource } from "./importSourceFormat";

const SOURCE: ImportSource = {
  batch_id: "00000000-0000-4000-8000-000000000001",
  sheet_name: "Data",
  row_number: 7,
  source: {
    A: { t: "n", v: "4" },
    B: { t: "s", v: "Pengusaha Contoh 104" },
    C: { t: "s", v: "0999010101900104" },
    E: { t: "s", v: "Desa Tidak Dikenal" },
    F: { t: "s", v: "Kecamatan Contoh Satu" },
    I: { t: "s", v: "sekitar 3 juta" },
    J: { t: "s", v: null },
    K: { t: "s", v: "catatan sintetis" },
  },
  header_columns: [
    { key: "A", header: "No" },
    { key: "B", header: "Nama Pemilik" },
  ],
  mapping: { no: "A", owner_name: "B", nik: "C", village: "E", district: "F", capital: "I", phone: "J", note: "K" },
  corrections: [
    { field: "village", action: "PILIH_DESA", value: "99.99.01.2001", by: "u", at: "2026-12-01T00:00:00Z", stale: false, cancelled: false },
    { field: "capital", action: "ISI_MODAL", value: 3000000, by: "u", at: "2026-12-01T00:00:00Z", stale: false, cancelled: true },
  ],
  capital_source_text: "sekitar 3 juta",
};

const CURRENT = {
  owner_name: "Pengusaha Contoh Diubah",
  nik: "0999010101900104",
  address: null,
  village_name: "Desa Contoh A",
  district_name: "Kecamatan Contoh Satu",
  business_type_raw: null,
  nib: null,
  capital_idr: null,
  phone: null,
};

describe("baris panel nilai sumber impor", () => {
  const rows = importSourceRows(SOURCE, CURRENT);
  const byKey = Object.fromEntries(rows.map((r) => [r.attribute, r]));

  it("hanya atribut usaha yang dipetakan, berdampingan dengan nilai terkini", () => {
    expect(rows.map((r) => r.attribute)).toEqual(["owner_name", "nik", "village", "district", "capital", "phone"]);
    expect(byKey.owner_name).toMatchObject({
      label: "Nama Pengusaha",
      column: "B",
      sourceText: "Pengusaha Contoh 104",
      currentText: "Pengusaha Contoh Diubah",
      differs: true,
    });
    expect(byKey.nik.differs).toBe(false);
  });

  it("kolom tak terpetakan dan kolom non-atribut tidak tampil", () => {
    expect(byKey.no).toBeUndefined();
    expect(byKey.note).toBeUndefined();
    expect(byKey.address).toBeUndefined();
  });

  it("koreksi aktif ditandai; koreksi batal tidak", () => {
    expect(byKey.village.corrected).toBe(true);
    expect(byKey.district.corrected).toBe(true);
    expect(byKey.capital.corrected).toBe(false);
    expect(byKey.owner_name.corrected).toBe(false);
  });

  it("nilai kosong tetap null, tidak diisi tanda rekaan", () => {
    expect(byKey.phone.sourceText).toBeNull();
    expect(byKey.phone.currentText).toBeNull();
    expect(byKey.phone.differs).toBe(false);
    expect(byKey.capital.currentText).toBeNull();
    expect(byKey.capital.differs).toBe(true);
  });

  it("modal dibandingkan menurut angka, bukan teks", () => {
    const same = importSourceRows(
      { ...SOURCE, source: { ...SOURCE.source, I: { t: "s", v: "Rp 1.500.000" } } },
      { ...CURRENT, capital_idr: 1500000 },
    );
    const capital = same.find((r) => r.attribute === "capital");
    expect(capital?.differs).toBe(false);
    expect(capital?.currentText).toBe(formatRupiah(1500000));
  });
});
