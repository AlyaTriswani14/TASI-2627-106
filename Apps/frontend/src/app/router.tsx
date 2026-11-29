// Rute berbahasa Indonesia (plan.md). Riwayat audit (/umkm/:id/riwayat) dan draf ditambahkan
// pada fase berikutnya.
import { createBrowserRouter, Navigate, Outlet, useLocation } from "react-router";
import { Layout } from "./Layout";
import { StateView } from "../components/StateView";
import { useAuth } from "../features/auth/AuthProvider";
import { LoginPage } from "../features/auth/LoginPage";
import { BusinessDetailPage } from "../features/businesses/BusinessDetailPage";
import { BusinessFormPage } from "../features/businesses/BusinessFormPage";
import { BusinessListPage } from "../features/businesses/BusinessListPage";

// Pelindung rute: tanpa sesi (401 dari /api/auth/me) diarahkan ke /masuk (US1-4).
// Server tetap penentu akses; pelindung ini hanya mengatur tampilan.
function RequireAuth() {
  const { state, reload } = useAuth();
  const location = useLocation();

  if (state.status === "loading") return <StateView state="loading" />;
  if (state.status === "error") {
    return <StateView state="error" message={state.message} onRetry={reload} />;
  }
  if (!state.user) return <Navigate to="/masuk" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}

export const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      { path: "masuk", element: <LoginPage /> },
      {
        element: <RequireAuth />,
        children: [
          { index: true, element: <Navigate to="/umkm" replace /> },
          { path: "umkm", element: <BusinessListPage /> },
          { path: "umkm/baru", element: <BusinessFormPage /> },
          { path: "umkm/:id", element: <BusinessDetailPage /> },
          { path: "umkm/:id/ubah", element: <BusinessFormPage /> },
        ],
      },
      { path: "*", element: <StateView state="error" message="Halaman tidak ditemukan." /> },
    ],
  },
]);
