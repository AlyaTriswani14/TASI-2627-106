// Validasi klien: kasus format yang sama dengan uji server T048 (SC-006, FR-010–FR-017, KT-12).
import { describe, expect, it } from "vitest";
import {
  emptyFormValues,
  MESSAGES,
  toPayload,
  validateForm,
  type FormRules,
  type FormValues,
} from "./validation";

const RULES: FormRules = {
  requiredFields: ["owner_name", "district_code", "village_code", "business_type_raw", "capital_idr", "nik"],
  annualSalesBands: ["S1", "S2"],
  marketingChannels: ["LANGSUNG", "MEDSOS"],
  trainingHistory: ["PRODUKSI"],
};

function valid(overrides: Partial<FormValues> = {}): FormValues {
  return {
    ...emptyFormValues(),
    district_code: "99.99.01",
    village_code: "99.99.01.2001",
    owner_name: "Pengusaha Contoh Validasi",
    nik: "0999010101900001",
    phone: "080012345678",
    business_name: "Usaha Contoh",
    business_type_raw: "tenun ulos",
    years_operating: "3",
    capital_idr: "2500000",
    annual_sales_band: "S1",
    has_nib: "ya",
    nib: "0123456789012",
    marketing_channels: ["LANGSUNG"],
    ...overrides,
  };
}

const errors = (values: FormValues, rules: FormRules = RULES) => validateForm(values, rules);

describe("validateForm", () => {
  it("menerima isian valid", () => {
    expect(errors(valid())).toEqual({});
  });

  it.each(["099901010190000", "09990101019000011", "09990101019000a1", "0999 0101 9000 01", " 0999010101900001"])(
    "menolak NIK %j",
    (nik) => {
      expect(errors(valid({ nik }))).toEqual({ nik: MESSAGES.nik });
    },
  );

  it("NIK kosong ditolak karena wajib", () => {
    expect(errors(valid({ nik: "" }))).toEqual({ nik: MESSAGES.required });
  });

  it.each(["012345678901", "01234567890123", "01234567890ab"])("menolak NIB %j", (nib) => {
    expect(errors(valid({ nib }))).toEqual({ nib: MESSAGES.nib });
  });

  it("menerima NIB kosong", () => {
    expect(errors(valid({ nib: "" }))).toEqual({});
    expect(errors(valid({ has_nib: "", nib: "" }))).toEqual({});
  });

  it("menolak NIB bertentangan, menerima 'memiliki NIB' tanpa nomor", () => {
    expect(errors(valid({ has_nib: "tidak", nib: "0123456789012" }))).toEqual({ nib: MESSAGES.nibConflict });
    expect(errors(valid({ has_nib: "ya", nib: "" }))).toEqual({});
  });

  it.each(["0800abc", "08+0012345", "0800 1234", "+", "1".repeat(21)])("menolak telepon %j", (phone) => {
    expect(errors(valid({ phone }))).toEqual({ phone: MESSAGES.phone });
  });

  it.each(["080012345678", "+6280012345678", ""])("menerima telepon %j", (phone) => {
    expect(errors(valid({ phone }))).toEqual({});
  });

  it.each(["-5", "2.5", "2,5 jt", "2.5jt", "true", "2500000.0", "9007199254740992"])("menolak modal %j", (capital_idr) => {
    expect(errors(valid({ capital_idr }))).toEqual({ capital_idr: MESSAGES.capital_idr });
  });

  it("menerima modal 0, menolak modal kosong karena wajib", () => {
    expect(errors(valid({ capital_idr: "0" }))).toEqual({});
    expect(errors(valid({ capital_idr: "" }))).toEqual({ capital_idr: MESSAGES.required });
  });

  it.each(["-1", "1.5", "satu"])("menolak lama usaha %j", (years_operating) => {
    expect(errors(valid({ years_operating }))).toEqual({ years_operating: MESSAGES.years_operating });
  });

  it.each(["0", "40", ""])("menerima lama usaha %j", (years_operating) => {
    expect(errors(valid({ years_operating }))).toEqual({});
  });

  it.each([
    ["owner_name", 150],
    ["business_name", 150],
    ["business_type_raw", 200],
    ["address", 500],
    ["main_product_description", 1000],
  ] as const)("menolak %s melebihi %i karakter tanpa memotong", (field, limit) => {
    expect(errors(valid({ [field]: "x".repeat(limit) }))).toEqual({});
    const result = errors(valid({ [field]: "x".repeat(limit + 1) }));
    expect(Object.keys(result)).toEqual([field]);
    expect(result[field]).toContain(`maksimal ${limit.toLocaleString("id-ID")}`);
  });

  it("menolak kode pilihan tak dikenal", () => {
    expect(errors(valid({ annual_sales_band: "X" }))).toEqual({ annual_sales_band: MESSAGES.option });
    expect(errors(valid({ marketing_channels: ["LANGSUNG", "X"] }))).toEqual({ marketing_channels: MESSAGES.option });
    expect(errors(valid({ training_history: ["X"] }))).toEqual({ training_history: MESSAGES.option });
  });

  it("melaporkan setiap atribut wajib yang kosong, termasuk hanya spasi", () => {
    expect(errors(valid({ owner_name: "", business_type_raw: "   ", capital_idr: "", nik: "" }))).toEqual({
      owner_name: MESSAGES.required,
      business_type_raw: MESSAGES.required,
      capital_idr: MESSAGES.required,
      nik: MESSAGES.required,
    });
  });

  it("atribut wajib dibaca dari form-options tanpa mengubah aturan format", () => {
    const custom = { ...RULES, requiredFields: ["owner_name", "district_code", "village_code", "phone"] };
    expect(errors(valid({ nik: "", capital_idr: "", phone: "" }), custom)).toEqual({ phone: MESSAGES.required });
    expect(errors(valid({ nik: "123" }), custom)).toEqual({ nik: MESSAGES.nik });
  });
});

describe("toPayload", () => {
  it("mengirim angka sebagai bilangan bulat dan kosong sebagai null, nol awal utuh", () => {
    const payload = toPayload(
      valid({ nik: "0000000000000001", nib: "0000000000001", phone: "0000123", years_operating: "", address: "" }),
    );
    expect(payload.capital_idr).toBe(2500000);
    expect(payload.years_operating).toBeNull();
    expect(payload.address).toBeNull();
    expect(payload.nik).toBe("0000000000000001");
    expect(payload.nib).toBe("0000000000001");
    expect(payload.phone).toBe("0000123");
    expect(payload.has_nib).toBe(true);
    expect(payload.has_pirt).toBeNull();
    expect(payload.marketing_channels).toEqual(["LANGSUNG"]);
  });

  it("modal kosong tetap null, bukan 0", () => {
    expect(toPayload(valid({ capital_idr: "" })).capital_idr).toBeNull();
    expect(toPayload(valid({ capital_idr: "0" })).capital_idr).toBe(0);
  });
});
