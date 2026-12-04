// Validasi format di klien untuk pesan langsung (research R10, KT-11). Aturan dan pesan sama
// dengan server (`schemas/businesses.py`, `services/validation.py`); server tetap penentu.
// Atribut wajib dibaca dari form-options (aturan sementara, menunggu keputusan dinas).

export type TriState = "" | "ya" | "tidak";

export interface FormValues {
  district_code: string;
  village_code: string;
  owner_name: string;
  nik: string;
  phone: string;
  address: string;
  business_name: string;
  business_type_raw: string;
  main_product_description: string;
  years_operating: string;
  capital_idr: string;
  annual_sales_band: string;
  has_nib: TriState;
  nib: string;
  has_pirt: TriState;
  has_halal: TriState;
  marketing_channels: string[];
  training_history: string[];
}

export type FieldName = keyof FormValues;

export interface FormRules {
  requiredFields: string[];
  annualSalesBands: string[];
  marketingChannels: string[];
  trainingHistory: string[];
}

export interface BusinessPayload {
  district_code: string;
  village_code: string;
  owner_name: string | null;
  nik: string | null;
  phone: string | null;
  address: string | null;
  business_name: string | null;
  business_type_raw: string | null;
  main_product_description: string | null;
  years_operating: number | null;
  capital_idr: number | null;
  annual_sales_band: string | null;
  has_nib: boolean | null;
  nib: string | null;
  has_pirt: boolean | null;
  has_halal: boolean | null;
  marketing_channels: string[];
  training_history: string[];
}

// Modal sampai bilangan bulat aman JavaScript; lama usaha sampai INTEGER PostgreSQL (KT-48).
const MAX_CAPITAL_IDR = Number.MAX_SAFE_INTEGER;
const MAX_INT32 = 2_147_483_647;

export const TEXT_LIMITS = {
  owner_name: 150,
  business_name: 150,
  business_type_raw: 200,
  address: 500,
  main_product_description: 1000,
} as const;

const TEXT_LABELS: Record<keyof typeof TEXT_LIMITS, string> = {
  owner_name: "Nama pengusaha",
  business_name: "Nama usaha",
  business_type_raw: "Jenis usaha",
  address: "Alamat",
  main_product_description: "Deskripsi produk utama",
};

function textMessage(field: keyof typeof TEXT_LIMITS): string {
  return `${TEXT_LABELS[field]} harus berupa teks, maksimal ${TEXT_LIMITS[field].toLocaleString("id-ID")} karakter.`;
}

export const MESSAGES = {
  required: "Isian ini wajib diisi.",
  nik: "NIK harus tepat 16 digit angka tanpa spasi.",
  nib: "NIB harus tepat 13 digit angka.",
  nibConflict: "Nomor NIB diisi padahal usaha dinyatakan tidak memiliki NIB.",
  phone: "Nomor telepon hanya berisi angka dengan tanda + opsional di awal, maksimal 20 karakter.",
  capital_idr: "Modal harus bilangan bulat rupiah penuh tanpa tanda minus, mis. 2500000.",
  years_operating: "Lama usaha harus bilangan bulat tahun, 0 atau lebih.",
  option: "Pilih dari daftar yang tersedia.",
  owner_name: textMessage("owner_name"),
  business_name: textMessage("business_name"),
  business_type_raw: textMessage("business_type_raw"),
  address: textMessage("address"),
  main_product_description: textMessage("main_product_description"),
} as const;

export function emptyFormValues(): FormValues {
  return {
    district_code: "",
    village_code: "",
    owner_name: "",
    nik: "",
    phone: "",
    address: "",
    business_name: "",
    business_type_raw: "",
    main_product_description: "",
    years_operating: "",
    capital_idr: "",
    annual_sales_band: "",
    has_nib: "",
    nib: "",
    has_pirt: "",
    has_halal: "",
    marketing_channels: [],
    training_history: [],
  };
}

const isBlank = (value: string | string[]) =>
  Array.isArray(value) ? value.length === 0 : value.trim() === "";

const DIGITS = /^[0-9]+$/;

function integerWithin(value: string, max: number): boolean {
  return DIGITS.test(value) && Number(value) <= max;
}

/** Pesan per isian; isian tanpa masalah tidak muncul. Satu pesan per isian. */
export function validateForm(values: FormValues, rules: FormRules): Partial<Record<FieldName, string>> {
  const errors: Partial<Record<FieldName, string>> = {};
  const set = (field: FieldName, message: string) => {
    if (!errors[field]) errors[field] = message;
  };

  for (const name of rules.requiredFields) {
    if (name in values && isBlank(values[name as FieldName])) set(name as FieldName, MESSAGES.required);
  }

  // Nilai tidak dipangkas: spasi di NIK/NIB/telepon ditolak, sama seperti server.
  if (!isBlank(values.nik) && !/^[0-9]{16}$/.test(values.nik)) set("nik", MESSAGES.nik);
  if (!isBlank(values.nib) && !/^[0-9]{13}$/.test(values.nib)) set("nib", MESSAGES.nib);
  if (!isBlank(values.phone) && !(/^\+?[0-9]+$/.test(values.phone) && values.phone.length <= 20)) {
    set("phone", MESSAGES.phone);
  }
  if (!isBlank(values.capital_idr) && !integerWithin(values.capital_idr, MAX_CAPITAL_IDR)) {
    set("capital_idr", MESSAGES.capital_idr);
  }
  if (!isBlank(values.years_operating) && !integerWithin(values.years_operating, MAX_INT32)) {
    set("years_operating", MESSAGES.years_operating);
  }
  for (const field of Object.keys(TEXT_LIMITS) as (keyof typeof TEXT_LIMITS)[]) {
    if (values[field].length > TEXT_LIMITS[field]) set(field, MESSAGES[field]);
  }

  if (values.has_nib === "tidak" && !isBlank(values.nib)) set("nib", MESSAGES.nibConflict);

  if (values.annual_sales_band !== "" && !rules.annualSalesBands.includes(values.annual_sales_band)) {
    set("annual_sales_band", MESSAGES.option);
  }
  if (values.marketing_channels.some((code) => !rules.marketingChannels.includes(code))) {
    set("marketing_channels", MESSAGES.option);
  }
  if (values.training_history.some((code) => !rules.trainingHistory.includes(code))) {
    set("training_history", MESSAGES.option);
  }
  return errors;
}

const textOrNull = (value: string) => (value.trim() === "" ? null : value);
const intOrNull = (value: string) => (value.trim() === "" ? null : Number(value));
const triState = (value: TriState) => (value === "" ? null : value === "ya");

/** Isi permintaan dari nilai formulir; kosong menjadi null (modal kosong tidak menjadi 0). */
export function toPayload(values: FormValues): BusinessPayload {
  return {
    district_code: values.district_code,
    village_code: values.village_code,
    owner_name: textOrNull(values.owner_name),
    nik: textOrNull(values.nik),
    phone: textOrNull(values.phone),
    address: textOrNull(values.address),
    business_name: textOrNull(values.business_name),
    business_type_raw: textOrNull(values.business_type_raw),
    main_product_description: textOrNull(values.main_product_description),
    years_operating: intOrNull(values.years_operating),
    capital_idr: intOrNull(values.capital_idr),
    annual_sales_band: textOrNull(values.annual_sales_band),
    has_nib: triState(values.has_nib),
    nib: textOrNull(values.nib),
    has_pirt: triState(values.has_pirt),
    has_halal: triState(values.has_halal),
    marketing_channels: values.marketing_channels,
    training_history: values.training_history,
  };
}
