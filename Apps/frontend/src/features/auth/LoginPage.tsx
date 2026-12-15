// Halaman /masuk. Pada mode demo menampilkan nama akun dan peran dari /api/meta tanpa kata sandi
// (FR-036, KT-20). Nilai kata sandi tidak pernah disimpan selain di state isian halaman ini.
import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { Field } from "../../components/Field";
import { IconVisibility, IconVisibilityOff } from "../../components/NavIcons";
import { ApiError, apiRequest } from "../../lib/api";
import { ROLE_LABELS, useAuth, type Role } from "./AuthProvider";
import { canAccessImports } from "../businesses/importVisibility";

function safeRedirectTarget(role: Role | undefined, rawFrom: string | undefined): string {
  if (!rawFrom || rawFrom === "/" || rawFrom === "/masuk") return "/";
  if (role === "PIMPINAN") return "/rekap";
  if ((rawFrom.startsWith("/impor") || rawFrom.startsWith("/duplikat")) && !canAccessImports(role)) {
    return "/umkm";
  }
  if (role === "OPERATOR_DESA" && rawFrom === "/rekap") return "/umkm";
  if (role === "STAF_DINAS" && (rawFrom === "/rekap" || rawFrom === "/draf" || rawFrom === "/umkm/baru" || rawFrom.endsWith("/ubah"))) {
    return "/umkm";
  }
  return rawFrom;
}

interface DemoAccount {
  username: string;
  role: Role;
  village_name: string | null;
}

interface Meta {
  mode: string;
  demo_accounts?: DemoAccount[];
}

export function LoginPage() {
  const { state, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);

  useEffect(() => {
    apiRequest<Meta>("/api/meta")
      .then((meta) => setDemoAccounts(meta.mode === "demo" ? (meta.demo_accounts ?? []) : []))
      .catch(() => setDemoAccounts([]));
  }, []);

  const rawFrom = (location.state as { from?: string } | null)?.from;
  if (state.status === "ready" && state.user) {
    return <Navigate to={safeRedirectTarget(state.user.role, rawFrom)} replace />;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const loggedInUser = await login(username.trim(), password);
      setPassword("");
      navigate(safeRedirectTarget(loggedInUser.role, rawFrom), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Terjadi kesalahan yang tidak terduga.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="mx-auto w-full max-w-md">
      <article className="flex flex-col gap-6 rounded-[var(--radius-card)] border border-line-soft bg-surface p-6 shadow-md md:p-8">
        <header className="flex flex-col items-center gap-2 text-center">
          <img
            src="/images/logo-pemkab-toba.png"
            alt="Lambang Pemerintah Kabupaten Toba"
            className="h-20 w-20 object-contain"
          />
          <div className="flex flex-col gap-1">
            <h1 className="font-headline text-[1.5rem] leading-[1.3] font-semibold tracking-[-0.02em] text-ink sm:text-[1.75rem]">
              Sistem Pendataan UMKM
            </h1>
            <p className="m-0 text-sm text-muted">
              Standardisasi KBLI 2025 • DKUKMPP Kabupaten Toba
            </p>
          </div>
          <span className="simulasi-label">Prototipe, data sintetis</span>
        </header>

        <form onSubmit={handleSubmit} noValidate>
          <Field id="username" label="Nama pengguna">
            <input
              id="username"
              name="username"
              autoComplete="username"
              placeholder="Masukkan nama pengguna"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </Field>

          <Field id="password" label="Kata sandi">
            <div className="relative flex items-center">
              <input
                id="password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                placeholder="Masukkan kata sandi"
                className="pr-12"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              <button
                type="button"
                aria-label={showPassword ? "Sembunyikan sandi" : "Tampilkan sandi"}
                className="absolute right-1.5 inline-flex min-h-9 w-9 items-center justify-center rounded-[var(--radius-control)] border-0 bg-transparent p-0 text-muted hover:bg-surface-low hover:text-ink"
                onClick={() => setShowPassword((prev) => !prev)}
              >
                {showPassword ? <IconVisibilityOff className="h-5 w-5" /> : <IconVisibility className="h-5 w-5" />}
              </button>
            </div>
          </Field>

          {error ? (
            <p className="alert alert-error" role="alert">
              {error}
            </p>
          ) : null}

          <button type="submit" className="mt-1 w-full" disabled={submitting || !username || !password}>
            {submitting ? "Memproses…" : "Masuk ke Sistem"}
          </button>
        </form>

        <footer className="flex flex-col items-center gap-2 border-t border-line-soft pt-4 text-center">
          <p className="m-0 text-xs leading-relaxed text-muted">
            Dinas Koperasi, UKM, Perdagangan dan Perindustrian
            <br />
            Kabupaten Toba
          </p>
          <Link className="text-xs font-semibold text-brand no-underline hover:underline" to="/referensi/kbli">
            Buka Penjelajah KBLI 2025 Publik
          </Link>
        </footer>
      </article>

      {demoAccounts.length > 0 ? (
        <aside className="mt-4 rounded-[var(--radius-card)] border border-line-soft bg-surface px-5 py-4 shadow-md">
          <h2 className="mt-0 mb-1 text-base font-semibold text-ink">Akun demo (mode demo)</h2>
          <p className="field-hint m-0 text-xs text-muted">
            Kata sandi tidak ditampilkan.
          </p>
          <ul className="mt-2 mb-0 list-disc space-y-1 pl-5 text-sm text-ink">
            {demoAccounts.map((account) => (
              <li key={account.username}>
                <code className="rounded bg-surface-low px-1.5 py-0.5 text-xs font-semibold text-primary">
                  {account.username}
                </code>{" "}
                — {ROLE_LABELS[account.role] ?? account.role}
                {account.village_name ? `, ${account.village_name}` : ""}
              </li>
            ))}
          </ul>
        </aside>
      ) : null}
    </section>
  );
}
