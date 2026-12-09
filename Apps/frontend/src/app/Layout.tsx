import { Link, NavLink, Outlet, useNavigate } from "react-router";
import { ROLE_LABELS, useAuth } from "../features/auth/AuthProvider";
import { ReloginDialog } from "../features/auth/ReloginDialog";
// Menu "Impor data" dan "Duplikat" hanya untuk staf dinas (fitur 002, T100).
import { canAccessImports } from "../features/businesses/importVisibility";
import { ApiError } from "../lib/api";
import { ConnectionBanner } from "./ConnectionBanner";
import { useToast } from "./ToastProvider";

export function Layout() {
  const { state, logout } = useAuth();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const user = state.status === "ready" ? state.user : null;

  async function handleLogout() {
    try {
      navigate("/masuk", { replace: true, state: null });
      await logout();
    } catch (error) {
      showToast(error instanceof ApiError ? error.message : "Gagal keluar. Coba lagi.", "error", "Gagal keluar.");
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header-inner">
          <div className="app-brand">
            {user ? (
              <Link className="app-title" to={user.role === "PIMPINAN" ? "/rekap" : "/umkm"}>
                Pendataan UMKM
              </Link>
            ) : (
              <span className="app-title">Pendataan UMKM</span>
            )}
            <span className="app-subtitle">Prototipe, data sintetis</span>
          </div>
          {canAccessImports(user?.role) ? (
            <nav className="app-nav" aria-label="Menu staf">
              <NavLink to="/umkm">Data usaha</NavLink>
              <NavLink to="/impor">Impor data</NavLink>
              <NavLink to="/duplikat">Duplikat</NavLink>
            </nav>
          ) : null}
          {user ? (
            <div className="app-user">
              <span className="app-user-name">
                <strong>{user.display_name}</strong>
                <span className="app-user-role">
                  {ROLE_LABELS[user.role]}
                  {user.village ? ` · ${user.village.name}` : ""}
                </span>
              </span>
              <button type="button" className="button-secondary" onClick={handleLogout}>
                Keluar
              </button>
            </div>
          ) : null}
        </div>
      </header>
      <ConnectionBanner />
      <main className="app-main">
        <Outlet />
      </main>
      <ReloginDialog />
    </div>
  );
}
