import { Outlet } from "react-router";

export function Layout() {
  return (
    <div className="app">
      <header className="app-header">
        <span className="app-title">Pendataan UMKM</span>
        <span className="app-subtitle">Prototipe, data sintetis</span>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
