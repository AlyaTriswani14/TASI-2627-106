import { useState } from "react";
import { Outlet, useNavigate } from "react-router";
import { ROLE_LABELS, useAuth } from "../features/auth/AuthProvider";
import { ApiError } from "../lib/api";

export function Layout() {
  const { state, logout } = useAuth();
  const navigate = useNavigate();
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const user = state.status === "ready" ? state.user : null;

  async function handleLogout() {
    setLogoutError(null);
    try {
      await logout();
      navigate("/masuk", { replace: true });
    } catch (error) {
      setLogoutError(error instanceof ApiError ? error.message : "Gagal keluar. Coba lagi.");
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <span className="app-title">Pendataan UMKM</span>
        <span className="app-subtitle">Prototipe, data sintetis</span>
        {user ? (
          <span className="app-user">
            {user.display_name} ({ROLE_LABELS[user.role]}
            {user.village ? `, ${user.village.name}` : ""})
            <button type="button" className="button-secondary" onClick={handleLogout}>
              Keluar
            </button>
          </span>
        ) : null}
      </header>
      {logoutError ? (
        <p className="form-error" role="alert">
          {logoutError}
        </p>
      ) : null}
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
