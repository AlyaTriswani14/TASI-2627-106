// Dialog masuk ulang saat 401 terjadi ketika formulir terbuka (FR-032, T088).
// Mempertahankan state formulir di bawahnya tanpa memuat ulang halaman; Keluar mengosongkan state.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Field } from "../../components/Field";
import { ModalDialog } from "../../components/ModalDialog";
import { ApiError } from "../../lib/api";
import { useAuth } from "./AuthProvider";

export function ReloginDialog() {
  const { state, sessionExpired, login, logout } = useAuth();
  const navigate = useNavigate();
  const currentUser = state.status === "ready" ? state.user : null;
  const [username, setUsername] = useState(currentUser?.username ?? "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const passwordRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (sessionExpired) {
      setUsername(currentUser?.username ?? "");
      setPassword("");
      setError(null);
      passwordRef.current?.focus();
    }
  }, [sessionExpired, currentUser?.username]);

  if (!sessionExpired || !currentUser) return null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (!username.trim() || !password) {
      setError("Nama pengguna dan kata sandi wajib diisi.");
      return;
    }
    setBusy(true);
    try {
      await login(username.trim(), password);
      setPassword("");
    } catch (err: unknown) {
      setError(err instanceof ApiError ? err.message : "Gagal masuk kembali. Coba lagi.");
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setBusy(true);
    try {
      await logout();
      navigate("/masuk", { replace: true });
    } catch (err: unknown) {
      setError(err instanceof ApiError ? err.message : "Gagal keluar. Coba lagi.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalDialog
      labelledBy="relogin-title"
      initialFocusRef={passwordRef}
      maxWidthClass="max-w-[440px]"
      zIndexClass="z-[130]"
    >
      <h2 id="relogin-title" className="mt-0">
        Sesi Anda berakhir
      </h2>
      <p className="text-muted">
        Masuk kembali untuk melanjutkan tanpa kehilangan isian di halaman ini, atau keluar untuk mengosongkan formulir.
      </p>

      {error ? (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      ) : null}

      <form onSubmit={handleSubmit} noValidate>
        <Field id="relogin-username" label="Nama pengguna" required>
          <input
            id="relogin-username"
            type="text"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </Field>
        <Field id="relogin-password" label="Kata sandi" required>
          <input
            ref={passwordRef}
            id="relogin-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={busy}>
            {busy ? "Memproses…" : "Masuk kembali"}
          </button>
          <button type="button" className="button-secondary" onClick={handleLogout} disabled={busy}>
            Keluar dan kosongkan formulir
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}
