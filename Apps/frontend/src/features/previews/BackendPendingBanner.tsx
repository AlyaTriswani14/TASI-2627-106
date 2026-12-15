// Spanduk ringkas keterangan pratinjau antarmuka untuk tahap T5/T6 yang backend-nya belum diterapkan (KT-190, KT-191).
export interface BackendPendingBannerProps {
  stage: "T5" | "T6" | "T5–T6";
  featureRef: string;
  requirementIds: string;
  summary: string;
  pendingItems: string[];
}

export function BackendPendingBanner({
  stage,
  featureRef,
  requirementIds,
  summary,
  pendingItems,
}: BackendPendingBannerProps) {
  return (
    <section
      className="mb-5 rounded-[var(--radius-card)] border border-gold/40 bg-gold-subtle/45 px-4 py-3 text-ink"
      role="status"
      aria-label="Catatan status backend belum diterapkan"
    >
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center rounded-full bg-primary-container px-2.5 py-0.5 text-xs font-semibold text-on-primary-container">
          Tahap {stage} · {featureRef} ({requirementIds})
        </span>
        <span className="simulasi-label">Pratinjau UI · Backend belum diterapkan</span>
      </div>
      <p className="m-0 text-sm leading-relaxed text-pretty text-ink">{summary}</p>
      {pendingItems.length > 0 ? (
        <details className="mt-2">
          <summary className="cursor-pointer text-xs font-semibold text-gold-ink select-none hover:underline">
            Lihat rincian backend &amp; kebijakan yang belum diterapkan ({pendingItems.length} butir)
          </summary>
          <ul className="mt-2 mb-0 list-disc space-y-1 pl-5 text-xs leading-relaxed text-muted">
            {pendingItems.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
