// Menu navigasi per peran dan pengunjung publik (fitur 003 T062; R6, KT-131, KT-179). Hanya mengatur
// tampilan; server tetap penentu akses. Referensi KBLI 2025 terbuka untuk publik maupun ketiga peran
// karena tidak memuat data usaha. Tautan "Benchmark" (khusus staf) ditambahkan bersama halamannya di Fase 6 (KT-160).
import type { Role } from "../features/auth/AuthProvider";

export interface NavItem {
  to: string;
  label: string;
}

const KBLI: NavItem = { to: "/referensi/kbli", label: "KBLI 2025" };

const NAV_ITEMS: Record<Role, NavItem[]> = {
  OPERATOR_DESA: [{ to: "/umkm", label: "Data usaha" }, KBLI],
  STAF_DINAS: [
    { to: "/umkm", label: "Data usaha" },
    { to: "/impor", label: "Impor data" },
    { to: "/duplikat", label: "Duplikat" },
    KBLI,
    { to: "/benchmark", label: "Benchmark" },
  ],
  PIMPINAN: [{ to: "/rekap", label: "Rekap" }, KBLI],
};

export function navItemsFor(role: Role | null | undefined): NavItem[] {
  return role ? NAV_ITEMS[role].map((item) => ({ ...item })) : [{ ...KBLI }];
}
