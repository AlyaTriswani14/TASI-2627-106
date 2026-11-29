// Rute berbahasa Indonesia (plan.md). Halaman fitur ditambahkan pada fase berikutnya.
import { createBrowserRouter } from "react-router";
import { Layout } from "./Layout";
import { StateView } from "../components/StateView";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      {
        index: true,
        element: (
          <StateView
            state="empty"
            message="Kerangka prototipe siap. Halaman masuk dan daftar UMKM dibuat pada tahap berikutnya."
          />
        ),
      },
      { path: "*", element: <StateView state="error" message="Halaman tidak ditemukan." /> },
    ],
  },
]);
