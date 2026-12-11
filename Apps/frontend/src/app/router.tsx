// Rute berbahasa Indonesia (plan.md). Riwayat audit (/umkm/:id/riwayat) tersedia pada Fase 4;
// draf (/draf) dan rekap (/rekap) ditambahkan pada fase berikutnya. Impor (/impor) khusus staf dinas
// (fitur 002, T051). Antrean duplikat (/duplikat) khusus staf dinas (fitur 002, T076).
// Fase 8 (T100): /impor* dan /duplikat* untuk operator dan pimpinan menampilkan "akses ditolak"
// (StateView), bukan pengalihan, agar penolakan terlihat jelas (quickstart 002 §4 no. 19–20).
import { createBrowserRouter, Navigate, Outlet, useLocation } from "react-router";
import { Layout } from "./Layout";
import { StateView } from "../components/StateView";
import { useAuth } from "../features/auth/AuthProvider";
import { LoginPage } from "../features/auth/LoginPage";
import { AuditHistoryPage } from "../features/businesses/AuditHistoryPage";
import { BusinessDetailPage } from "../features/businesses/BusinessDetailPage";
import { BusinessFormPage } from "../features/businesses/BusinessFormPage";
import { BusinessListPage } from "../features/businesses/BusinessListPage";
import { IMPORT_ACCESS_DENIED_MESSAGE, canAccessImports } from "../features/businesses/importVisibility";
import { DraftsPage } from "../features/drafts/DraftsPage";
import { DuplicatePairPage } from "../features/duplicates/DuplicatePairPage";
import { DuplicatePairsPage } from "../features/duplicates/DuplicatePairsPage";
import { ImportListPage } from "../features/imports/ImportListPage";
import { BenchmarkPage } from "../features/benchmark/BenchmarkPage";
import { BenchmarkRunPage } from "../features/benchmark/BenchmarkRunPage";
import { KbliDetailPage } from "../features/kbli/KbliDetailPage";
import { KbliExplorerPage } from "../features/kbli/KbliExplorerPage";
import { ImportPreviewPage } from "../features/imports/ImportPreviewPage";
import { ImportUploadPage } from "../features/imports/ImportUploadPage";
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

// Impor dan duplikat hanya untuk staf dinas (fitur 002, FR-029); server tetap menolak peran lain
// dengan 403. Peran lain melihat halaman akses ditolak (T100).
function RequireStaff() {
  const { state } = useAuth();
  if (state.status === "ready" && !canAccessImports(state.user?.role)) {
    return <StateView state="error" message={IMPORT_ACCESS_DENIED_MESSAGE} />;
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
          // Referensi KBLI 2025 untuk ketiga peran: di bawah RequireAuth, di luar RequireNotLeader
          // (fitur 003 T062, R6).
          { path: "referensi/kbli", element: <KbliExplorerPage /> },
          { path: "referensi/kbli/:kode", element: <KbliDetailPage /> },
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
          {
            // Di luar RequireNotLeader: pimpinan juga melihat "akses ditolak", bukan /rekap.
            element: <RequireStaff />,
            children: [
              { path: "impor", element: <ImportListPage /> },
              { path: "impor/baru", element: <ImportUploadPage /> },
              { path: "impor/:id", element: <ImportPreviewPage /> },
              { path: "duplikat", element: <DuplicatePairsPage /> },
              { path: "duplikat/:id", element: <DuplicatePairPage /> },
              { path: "benchmark", element: <BenchmarkPage /> },
              { path: "benchmark/:id", element: <BenchmarkRunPage /> },
            ],
          },
        ],
      },
      { path: "*", element: <StateView state="error" message="Halaman tidak ditemukan." /> },
    ],
  },
]);
