// Rute berbahasa Indonesia (plan.md). Riwayat audit (/umkm/:id/riwayat) tersedia pada Fase 4;
// draf (/draf) dan rekap (/rekap) ditambahkan pada fase berikutnya.
import { createBrowserRouter, Navigate, Outlet, useLocation } from "react-router";
import { Layout } from "./Layout";
import { StateView } from "../components/StateView";
import { useAuth } from "../features/auth/AuthProvider";
import { LoginPage } from "../features/auth/LoginPage";
import { AuditHistoryPage } from "../features/businesses/AuditHistoryPage";
import { BusinessDetailPage } from "../features/businesses/BusinessDetailPage";
import { BusinessFormPage } from "../features/businesses/BusinessFormPage";
import { BusinessListPage } from "../features/businesses/BusinessListPage";
import { DraftsPage } from "../features/drafts/DraftsPage";
import { SummaryNoticePage } from "../features/summary/SummaryNoticePage";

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

// Pimpinan hanya mengakses /rekap pada fitur 001 (FR-005, T093).
function RequireNotLeader() {
  const { state } = useAuth();
  if (state.status === "ready" && state.user?.role === "PIMPINAN") {
    return <Navigate to="/rekap" replace />;
  }
  return <Outlet />;
}

// Rute tulis/draf hanya untuk operator desa; staf diarahkan ke /umkm (T092).
function RequireOperator() {
  const { state } = useAuth();
  if (state.status === "ready" && state.user?.role !== "OPERATOR_DESA") {
    return <Navigate to="/umkm" replace />;
  }
  return <Outlet />;
}

function RequireLeader() {
  const { state } = useAuth();
  if (state.status === "ready" && state.user?.role !== "PIMPINAN") {
    return <Navigate to="/umkm" replace />;
  }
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
          {
            element: <RequireLeader />,
            children: [{ path: "rekap", element: <SummaryNoticePage /> }],
          },
          {
            element: <RequireNotLeader />,
            children: [
              { index: true, element: <Navigate to="/umkm" replace /> },
              { path: "umkm", element: <BusinessListPage /> },
              { path: "umkm/:id", element: <BusinessDetailPage /> },
              { path: "umkm/:id/riwayat", element: <AuditHistoryPage /> },
              {
                element: <RequireOperator />,
                children: [
                  { path: "umkm/baru", element: <BusinessFormPage /> },
                  { path: "umkm/:id/ubah", element: <BusinessFormPage /> },
                  { path: "draf", element: <DraftsPage /> },
                ],
              },
            ],
          },
        ],
      },
      { path: "*", element: <StateView state="error" message="Halaman tidak ditemukan." /> },
    ],
  },
]);
