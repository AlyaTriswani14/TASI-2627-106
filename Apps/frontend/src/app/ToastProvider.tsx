// Pop-up notifikasi global di bagian atas layar: dapat ditutup manual dengan tombol × atau
// otomatis hilang setelah 5 detik.
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

export type ToastKind = "success" | "error" | "warning" | "info";

export interface ToastItem {
  id: number;
  kind: ToastKind;
  title?: string;
  message: string;
}

interface ToastContextValue {
  showToast: (message: string, kind?: ToastKind, title?: string) => void;
  dismissToast: (id: number) => void;
}

const AUTO_DISMISS_MS = 5000;

const ToastContext = createContext<ToastContextValue | null>(null);

const DEFAULT_TITLES: Record<ToastKind, string> = {
  success: "Berhasil.",
  error: "Gagal.",
  warning: "Perhatian.",
  info: "Informasi.",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(1);
  const timers = useRef<Map<number, number>>(new Map());

  const dismissToast = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timers.current.delete(id);
    }
    setToasts((current) => current.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, kind: ToastKind = "info", title?: string) => {
      const id = nextId.current++;
      setToasts((current) => [...current.slice(-2), { id, kind, title, message }]);
      const timer = window.setTimeout(() => {
        timers.current.delete(id);
        setToasts((current) => current.filter((item) => item.id !== id));
      }, AUTO_DISMISS_MS);
      timers.current.set(id, timer);
    },
    [],
  );

  useEffect(() => {
    const map = timers.current;
    return () => {
      for (const timer of map.values()) {
        window.clearTimeout(timer);
      }
      map.clear();
    };
  }, []);

  return (
    <ToastContext.Provider value={{ showToast, dismissToast }}>
      {children}
      {toasts.length > 0 ? (
        <div
          className="pointer-events-none fixed top-3 left-1/2 z-[250] grid w-[min(calc(100%-1.5rem),34rem)] -translate-x-1/2 gap-2 print:hidden"
          aria-live="polite"
          aria-label="Notifikasi"
        >
          {toasts.map((toast) => (
            <div
              key={toast.id}
              className={`toast toast-${toast.kind} pointer-events-auto flex items-start justify-between gap-3 rounded-[var(--radius-card)] border border-l-[5px] px-3.5 py-3 shadow-[0_8px_24px_rgba(15,23,42,0.14)] transition duration-200 ease-civic starting:opacity-0 starting:-translate-y-2`}
              role={toast.kind === "error" ? "alert" : "status"}
            >
              <div className="min-w-0 text-[0.9375rem] leading-[1.4]">
                <strong>{toast.title ?? DEFAULT_TITLES[toast.kind]}</strong> <span>{toast.message}</span>
              </div>
              <button
                type="button"
                className="toast-close flex-none min-w-8 min-h-8 p-0 text-lg leading-none"
                aria-label="Tutup notifikasi"
                onClick={() => dismissToast(toast.id)}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      ) : null}
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast harus dipakai di dalam ToastProvider");
  }
  return ctx;
}
