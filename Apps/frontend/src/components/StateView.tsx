// Keadaan kosong, memuat (dengan skeleton placeholder), dan gagal.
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

const SKELETON_ROWS = [
  { title: "w-2/5", detail: "w-3/4" },
  { title: "w-1/2", detail: "w-2/3" },
  { title: "w-1/3", detail: "w-3/5" },
] as const;

export function StateView({ state, message, onRetry }: StateViewProps) {
  if (state === "loading") {
    return (
      <div
        className="state-view state-loading min-w-0 max-w-full rounded-[var(--radius-card)] border border-solid border-line bg-surface px-5 py-6 text-center text-muted [overflow-wrap:anywhere]"
        role="status"
        aria-busy="true"
      >
        <div className="inline-flex items-center justify-center gap-2">
          <span
            aria-hidden="true"
            className="h-4 w-4 animate-spin rounded-full border-2 border-brand border-t-transparent"
          />
          <p className="m-0 text-sm font-semibold text-muted">{message ?? DEFAULT_MESSAGES.loading}</p>
        </div>
        <div className="mt-4 grid gap-2.5 text-left" aria-hidden="true">
          {SKELETON_ROWS.map((row, idx) => (
            <div
              key={idx}
              className="animate-pulse rounded-[var(--radius-control)] border border-line-soft bg-slate-50/80 px-3.5 py-3"
            >
              <div className="flex items-center justify-between gap-3">
                <div className={`h-3.5 rounded bg-slate-200 ${row.title}`} />
                <div className="h-3.5 w-16 shrink-0 rounded-full bg-slate-200" />
              </div>
              <div className={`mt-2 h-2.5 rounded bg-slate-200/80 ${row.detail}`} />
            </div>
          ))}
        </div>
      </div>
    );
  }

  const tone =
    state === "error"
      ? "state-error border-solid border-danger bg-danger-bg text-danger"
      : "border-dashed border-line bg-surface text-muted";
  return (
    <div
      className={`state-view state-${state} min-w-0 max-w-full rounded-[var(--radius-card)] border px-4 py-8 text-center [overflow-wrap:anywhere] [&>p]:mt-0 [&>p]:mb-2 ${tone}`}
      role={state === "error" ? "alert" : "status"}
    >
      <p>{message ?? DEFAULT_MESSAGES[state]}</p>
      {state === "error" && onRetry ? (
        <button type="button" onClick={onRetry}>
          Coba lagi
        </button>
      ) : null}
    </div>
  );
}
