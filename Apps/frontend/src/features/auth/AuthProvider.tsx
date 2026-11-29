// Status sesi dari GET /api/auth/me (contracts/api.md §3.2). Token ada di cookie HttpOnly,
// tidak pernah terbaca JavaScript; tidak ada penyimpanan perangkat (FR-032).
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, apiRequest } from "../../lib/api";

export type Role = "OPERATOR_DESA" | "STAF_DINAS" | "PIMPINAN";

export interface User {
  id: string;
  username: string;
  display_name: string;
  role: Role;
  village: { code: string; name: string; district_code: string; district_name: string } | null;
}

export const ROLE_LABELS: Record<Role, string> = {
  OPERATOR_DESA: "Operator desa",
  STAF_DINAS: "Staf dinas",
  PIMPINAN: "Pimpinan",
};

type AuthState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; user: User | null };

interface AuthContextValue {
  state: AuthState;
  reload: () => void;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Dipanggil halaman yang menerima 401 agar pengguna diarahkan ke /masuk. */
  onUnauthenticated: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  const reload = useCallback(() => {
    setState({ status: "loading" });
    apiRequest<User>("/api/auth/me")
      .then((user) => setState({ status: "ready", user }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
          setState({ status: "ready", user: null });
        } else {
          setState({
            status: "error",
            message: error instanceof ApiError ? error.message : "Gagal memuat sesi.",
          });
        }
      });
  }, []);

  useEffect(reload, [reload]);

  const login = useCallback(async (username: string, password: string) => {
    const user = await apiRequest<User>("/api/auth/login", {
      method: "POST",
      body: { username, password },
    });
    setState({ status: "ready", user });
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
    } catch (error) {
      // Sesi yang sudah berakhir tetap dianggap keluar; kegagalan lain dilaporkan.
      if (!(error instanceof ApiError && error.kind === "UNAUTHENTICATED")) throw error;
    }
    setState({ status: "ready", user: null });
  }, []);

  const onUnauthenticated = useCallback(() => setState({ status: "ready", user: null }), []);

  return (
    <AuthContext.Provider value={{ state, reload, login, logout, onUnauthenticated }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth harus dipakai di dalam AuthProvider");
  return value;
}
