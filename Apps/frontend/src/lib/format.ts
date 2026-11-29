// Format tampilan dan pengenal permintaan.

const WIB = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta",
  dateStyle: "medium",
  timeStyle: "short",
});

/** Waktu dari server (UTC) ditampilkan dalam WIB. */
export function formatWib(iso: string | null): string {
  return iso ? `${WIB.format(new Date(iso))} WIB` : "—";
}

/** Rupiah penuh, mis. "Rp 2.500.000". */
export function formatRupiah(value: number | null): string {
  return value === null ? "—" : `Rp ${value.toLocaleString("id-ID")}`;
}

export function formatYesNo(value: boolean | null): string {
  return value === null ? "—" : value ? "Ya" : "Tidak";
}

/**
 * UUID v4 untuk header Idempotency-Key. `crypto.randomUUID` hanya ada pada konteks aman
 * (https/localhost); ponsel yang membuka lewat alamat IP jaringan lokal memakai getRandomValues.
 */
export function newRequestKey(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
