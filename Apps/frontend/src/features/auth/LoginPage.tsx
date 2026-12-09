// Halaman /masuk. Pada mode demo menampilkan nama akun dan peran dari /api/meta tanpa kata sandi
// (FR-036, KT-20). Nilai kata sandi tidak pernah disimpan selain di state isian halaman ini.
import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { Field } from "../../components/Field";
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
    <section className="login">
      <div className="card login-card">
        <h1>Masuk ke Pendataan UMKM</h1>
        <p className="muted login-subtitle">Prototipe, data sintetis. Masuk dengan akun operator atau staf.</p>
        <form onSubmit={handleSubmit} noValidate>
          <Field id="username" label="Nama pengguna">
            <input
              id="username"
              name="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </Field>
          <Field id="password" label="Kata sandi">
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </Field>
          {error ? (
            <p className="alert alert-error" role="alert">
              {error}
            </p>
          ) : null}
          <button type="submit" className="button-block" disabled={submitting || !username || !password}>
            {submitting ? "Memproses…" : "Masuk"}
          </button>
        </form>
      </div>

      {demoAccounts.length > 0 ? (
        <aside className="demo-accounts">
          <h2>Akun demo (mode demo)</h2>
          <p className="field-hint">
            Kata sandi tidak ditampilkan; tanyakan kepada pengelola prototipe.
          </p>
          <ul>
            {demoAccounts.map((account) => (
              <li key={account.username}>
                <code>{account.username}</code> — {ROLE_LABELS[account.role] ?? account.role}
                {account.village_name ? `, ${account.village_name}` : ""}
              </li>
            ))}
          </ul>
        </aside>
      ) : null}
    </section>
  );
}
