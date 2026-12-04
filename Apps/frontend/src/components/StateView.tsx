// Keadaan kosong, memuat, dan gagal.
interface StateViewProps {
  state: "empty" | "loading" | "error";
  message?: string;
  onRetry?: () => void;
}

const DEFAULT_MESSAGES = {
  empty: "Belum ada data.",
  loading: "Memuat…",
  error: "Gagal memuat data.",
};

export function StateView({ state, message, onRetry }: StateViewProps) {
  return (
    <div className={`state-view state-${state}`} role={state === "error" ? "alert" : "status"}>
      <p>{message ?? DEFAULT_MESSAGES[state]}</p>
      {state === "error" && onRetry ? (
        <button type="button" onClick={onRetry}>
          Coba lagi
        </button>
      ) : null}
    </div>
  );
}
