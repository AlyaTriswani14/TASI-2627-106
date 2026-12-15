import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { IconCloudDone, IconForRoute, IconLogout, IconShield } from "../components/NavIcons";
import { ROLE_LABELS, useAuth, type Role } from "../features/auth/AuthProvider";
import { ReloginDialog } from "../features/auth/ReloginDialog";
// Menu "Impor data" dan "Duplikat" hanya untuk staf dinas (fitur 002, T100).
import { canAccessImports } from "../features/businesses/importVisibility";
import { ApiError } from "../lib/api";
import { ConnectionBanner } from "./ConnectionBanner";
// Menu per peran dan akses publik "KBLI 2025" (fitur 003, T062, KT-179).
import { navItemsFor, type NavItem } from "./navItems";
import { useToast } from "./ToastProvider";

function initialsFor(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

const NAV_LINK_CLASS =
  "inline-flex lg:flex min-h-11 items-center gap-2.5 rounded-[var(--radius-control)] px-3 py-2 text-sm font-medium text-muted no-underline transition-colors duration-150 hover:bg-surface-low hover:text-ink aria-[current=page]:bg-primary-container aria-[current=page]:text-on-primary-container aria-[current=page]:font-semibold";

interface PreviewNavItem {
  to: string;
  label: string;
  stage: "T5" | "T6" | "T5–T6";
}

const PREVIEW_NAV_ITEMS: Partial<Record<Role, PreviewNavItem[]>> = {
  OPERATOR_DESA: [
    { to: "/beranda", label: "Beranda Desa", stage: "T5–T6" },
    { to: "/riwayat-pengiriman", label: "Riwayat Pengiriman", stage: "T6" },
  ],
  STAF_DINAS: [
    { to: "/antrean-verifikasi", label: "Antrean Verifikasi", stage: "T5" },
    { to: "/rekapitulasi", label: "Rekapitulasi", stage: "T6" },
    { to: "/pemeringkatan-saw", label: "Pemeringkatan SAW", stage: "T6" },
    { to: "/ekspor", label: "Ekspor Data", stage: "T6" },
  ],
};

function SidebarFooter({ role }: { role: Role }) {
  if (role === "OPERATOR_DESA") {
    return (
      <div className="hidden flex-col gap-1.5 border-t border-line-soft p-4 lg:flex">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
          <IconCloudDone className="h-4 w-4 shrink-0 text-success" />
          <span>Draf tersimpan aman di server</span>
        </div>
        <p className="m-0 text-xs leading-relaxed text-muted">
          Isian terjaga selama sesi aktif saat koneksi terganggu.
        </p>
      </div>
    );
  }
  if (role === "STAF_DINAS") {
    return (
      <div className="hidden flex-col gap-1 border-t border-line-soft p-4 lg:flex">
        <span className="text-xs font-medium text-muted">Format Impor Didukung</span>
        <span className="text-xs font-semibold text-primary">Excel (.xlsx), maks. 10 MB</span>
      </div>
    );
  }
  return (
    <div className="hidden flex-col gap-1 border-t border-line-soft p-4 lg:flex">
      <span className="text-xs font-semibold text-primary">DKUKMPP Kabupaten Toba</span>
      <span className="text-xs text-muted">Akses baca ringkasan &amp; rujukan KBLI 2025.</span>
    </div>
  );
}

function SidebarNavLink({ item }: { item: NavItem }) {
  return (
    <NavLink to={item.to} className={NAV_LINK_CLASS}>
      {IconForRoute(item.to, "h-5 w-5 shrink-0")}
      <span>{item.label}</span>
    </NavLink>
  );
}

function AppFooter() {
  return (
    <footer className="mt-8 border-t border-line-soft pt-4 text-xs text-muted print:hidden">
      <div className="flex flex-col items-start justify-between gap-1 sm:flex-row sm:items-center">
        <p className="m-0">Dinas Koperasi, UKM, Perdagangan dan Perindustrian (DKUKMPP) Kabupaten Toba</p>
        <p className="m-0">Mengacu pada KBLI 2025 (Peraturan BPS No. 7 Tahun 2025)</p>
      </div>
    </footer>
  );
}

export function Layout() {
  const { state, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const { showToast } = useToast();
  const user = state.status === "ready" ? state.user : null;
  const navItems = navItemsFor(user?.role);

  async function handleLogout() {
    try {
      await logout();
      navigate("/masuk", { replace: true, state: null });
    } catch (error) {
      showToast(error instanceof ApiError ? error.message : "Gagal keluar. Coba lagi.", "error", "Gagal keluar.");
    }
  }

  // Halaman /masuk tanpa sesi memakai kanvas penuh biru tua Pemkab Toba (sesuai desain Stitch).
  if (!user && location.pathname === "/masuk") {
    return (
      <div className="min-h-screen bg-primary text-ink print:bg-white">
        <ConnectionBanner />
        <main className="app-main flex min-h-screen flex-col items-center justify-center p-4 md:p-6 print:p-0">
          <Outlet />
        </main>
        <ReloginDialog />
      </div>
    );
  }

  const isStaff = user?.role === "STAF_DINAS";
  const operationalItems = isStaff ? navItems.filter((item) => item.to !== "/benchmark") : navItems;
  const researchItems = isStaff ? navItems.filter((item) => item.to === "/benchmark") : [];
  const previewItems = user ? (PREVIEW_NAV_ITEMS[user.role] ?? []) : [];

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink print:bg-white">
      <header className="app-header sticky top-0 z-30 border-b border-line-soft bg-surface shadow-[var(--shadow-card)] print:hidden">
        <div className="flex min-h-16 flex-wrap items-center justify-between gap-x-4 gap-y-2 px-3 py-2 lg:px-6">
          <div className="flex min-w-0 flex-wrap items-center gap-2.5 sm:gap-3">
            <Link
              className="flex min-w-0 items-center gap-2.5 rounded-[var(--radius-control)] no-underline hover:opacity-90"
              to={user ? (user.role === "PIMPINAN" ? "/rekap" : "/umkm") : "/referensi/kbli"}
            >
              <img
                src="/images/logo-pemkab-toba.png"
                alt="Lambang Pemerintah Kabupaten Toba"
                className="h-9 w-9 shrink-0 object-contain lg:hidden"
              />
              <img
                src="/images/logo-dkukmpp-toba.png"
                alt="Pemerintah Kabupaten Toba — DKUKMPP"
                className="hidden h-10 w-auto shrink-0 object-contain lg:block"
              />
              <div className="flex min-w-0 flex-col lg:border-l lg:border-line-soft lg:pl-3">
                <span className="font-headline text-[0.9375rem] leading-tight font-semibold text-primary sm:text-base">
                  Pendataan UMKM &amp; KBLI
                </span>
                <span className="text-xs text-muted lg:hidden">DKUKMPP Kabupaten Toba</span>
              </div>
            </Link>
            <span className="simulasi-label hidden sm:inline-flex">Prototipe, data sintetis</span>
          </div>

          {user ? (
            <div className="flex w-full items-center justify-between gap-3 border-t border-line-soft pt-2 sm:w-auto sm:justify-end sm:border-t-0 sm:pt-0">
              <div className="hidden items-center gap-1.5 rounded-full bg-primary-container px-2.5 py-1 text-xs font-semibold text-on-primary-container md:inline-flex">
                <IconShield className="h-4 w-4 shrink-0" />
                <span>{ROLE_LABELS[user.role]}</span>
              </div>

              <div className="flex min-w-0 items-center gap-2.5 md:border-l md:border-line-soft md:pl-3">
                <div
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-white"
                  aria-hidden="true"
                >
                  {initialsFor(user.display_name)}
                </div>
                <span className="flex min-w-0 flex-col leading-tight">
                  <strong className="truncate text-sm font-semibold text-ink">{user.display_name}</strong>
                  <span className="truncate text-xs text-muted">
                    <span className="md:hidden">{ROLE_LABELS[user.role]}</span>
                    {user.village ? (
                      <>
                        <span className="md:hidden"> · </span>
                        {user.village.name}
                      </>
                    ) : null}
                  </span>
                </span>
              </div>

              <button type="button" className="button-secondary gap-1.5 px-3 text-sm" onClick={handleLogout}>
                <IconLogout className="h-4 w-4 shrink-0" />
                <span>Keluar</span>
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2 sm:ml-auto">
              <nav className="app-nav flex flex-wrap items-center gap-1.5" aria-label="Menu utama">
                {navItems.map((item) => (
                  <NavLink key={item.to} to={item.to} className={NAV_LINK_CLASS}>
                    {IconForRoute(item.to, "h-5 w-5 shrink-0")}
                    <span>{item.label}</span>
                  </NavLink>
                ))}
              </nav>
              {state.status === "ready" ? (
                <Link className="button text-sm" to="/masuk">
                  Masuk
                </Link>
              ) : null}
            </div>
          )}
        </div>
      </header>

      <ConnectionBanner />

      {user ? (
        <div className="flex flex-1 flex-col lg:flex-row">
          <aside
            aria-label={canAccessImports(user.role) ? "Navigasi Staf Dinas" : "Navigasi Utama"}
            className="w-full shrink-0 border-b border-line-soft bg-surface lg:sticky lg:top-16 lg:flex lg:h-[calc(100vh-4rem)] lg:w-64 lg:flex-col lg:justify-between lg:overflow-y-auto lg:border-r lg:border-b-0 print:hidden"
          >
            <div className="flex flex-col">
              <nav
                className="app-nav flex flex-wrap gap-1.5 px-3 py-2 lg:flex-col lg:gap-1 lg:p-4"
                aria-label={canAccessImports(user.role) ? "Menu staf" : "Menu utama"}
              >
                {operationalItems.map((item) => (
                  <SidebarNavLink key={item.to} item={item} />
                ))}
                {researchItems.length > 0 ? (
                  <>
                    <div
                      role="separator"
                      className="my-1 w-full border-t border-line-soft lg:my-2"
                      aria-hidden="true"
                    />
                    <span className="hidden px-3 pt-1 pb-1 text-[11px] font-semibold tracking-wider text-subtle uppercase lg:block">
                      Alat Penelitian
                    </span>
                    {researchItems.map((item) => (
                      <SidebarNavLink key={item.to} item={item} />
                    ))}
                  </>
                ) : null}
              </nav>
              {previewItems.length > 0 ? (
                <>
                  <details className="border-t border-line-soft px-3 py-1.5 lg:hidden">
                    <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between text-xs font-semibold tracking-wider text-subtle uppercase">
                      <span>Pratinjau UI (T5–T6) · {previewItems.length} layar</span>
                      <span aria-hidden="true" className="text-[11px] font-medium normal-case text-brand">
                        Buka/Tutup ▾
                      </span>
                    </summary>
                    <nav
                      className="app-nav-preview flex flex-wrap gap-1.5 pt-1 pb-2"
                      aria-label="Pratinjau tahap berikutnya (ponsel)"
                    >
                      {previewItems.map((item) => (
                        <NavLink key={item.to} to={item.to} className={`${NAV_LINK_CLASS} justify-between`}>
                          <span className="flex items-center gap-2">
                            {IconForRoute(item.to, "h-5 w-5 shrink-0")}
                            <span>{item.label}</span>
                          </span>
                          <span className="rounded-full border border-gold/40 bg-gold-subtle px-2 py-0.5 text-[11px] font-semibold text-gold-ink">
                            {item.stage}
                          </span>
                        </NavLink>
                      ))}
                    </nav>
                  </details>
                  <nav
                    className="app-nav-preview hidden flex-col gap-1 border-t border-line-soft px-4 pt-3 pb-4 lg:flex"
                    aria-label="Pratinjau tahap berikutnya"
                  >
                    <span className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-subtle uppercase">
                      Pratinjau UI (Belum Backend)
                    </span>
                    {previewItems.map((item) => (
                      <NavLink key={item.to} to={item.to} className={`${NAV_LINK_CLASS} justify-between`}>
                        <span className="flex items-center gap-2.5">
                          {IconForRoute(item.to, "h-5 w-5 shrink-0")}
                          <span>{item.label}</span>
                        </span>
                        <span className="rounded-full border border-gold/40 bg-gold-subtle px-2 py-0.5 text-[11px] font-semibold text-gold-ink">
                          {item.stage}
                        </span>
                      </NavLink>
                    ))}
                  </nav>
                </>
              ) : null}
            </div>
            <SidebarFooter role={user.role} />
          </aside>
          <main className="app-main flex min-w-0 flex-1 flex-col justify-between p-3 md:p-6 print:p-0">
            <div className="min-w-0 flex-1">
              <Outlet />
            </div>
            <AppFooter />
          </main>
        </div>
      ) : (
        <main className="app-main mx-auto flex w-full max-w-[1160px] flex-1 flex-col justify-between p-3 md:p-6 print:max-w-none print:p-0">
          <div className="min-w-0 flex-1">
            <Outlet />
          </div>
          <AppFooter />
        </main>
      )}
      <ReloginDialog />
    </div>
  );
}
