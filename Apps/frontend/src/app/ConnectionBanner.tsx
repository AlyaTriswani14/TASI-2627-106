// Banner status koneksi saat offline atau permintaan jaringan gagal (T085, FR-006).
import { useOnlineStatus } from "../lib/useOnlineStatus";

export function ConnectionBanner() {
  const online = useOnlineStatus();
  if (online) return null;

  return (
    <div className="alert alert-warning app-alert connection-banner" role="status" aria-live="polite">
      <strong>Koneksi terputus.</strong> Isian di halaman tetap dipertahankan selama tab ini terbuka; simpan kembali setelah tersambung.
    </div>
  );
}
