// Banner status koneksi saat offline atau permintaan jaringan gagal (T085, FR-006).
import { useOnlineStatus } from "../lib/useOnlineStatus";

export function ConnectionBanner() {
  const online = useOnlineStatus();
  if (online) return null;

  return (
    <div
      className="alert alert-warning mx-auto mt-3 mb-0 max-w-[1120px] rounded-[var(--radius-control)] border border-l-[5px] border-[#d97706] bg-warning-bg px-4 py-3 text-warning [overflow-wrap:anywhere] print:hidden"
      role="status"
      aria-live="polite"
    >
      <strong>Koneksi terputus.</strong> Isian di halaman tetap dipertahankan selama tab ini terbuka; simpan kembali setelah tersambung.
    </div>
  );
}
