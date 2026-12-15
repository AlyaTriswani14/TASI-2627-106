// Spanduk keterangan pratinjau antarmuka untuk tahap T5/T6 yang backend-nya belum diterapkan (KT-190).
import { Card } from "../../components/Card";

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
    <Card
      as="section"
      padding="compact"
      className="mb-4 border-l-[5px] border-l-primary"
      role="status"
      aria-label="Catatan status backend belum diterapkan"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center rounded-full bg-primary-container px-2.5 py-0.5 text-xs font-semibold text-on-primary-container">
          Tahap {stage} · {featureRef} ({requirementIds})
        </span>
        <span className="simulasi-label">Pratinjau UI · Backend belum diterapkan</span>
      </div>
      <p className="mt-0 mb-2 text-sm leading-relaxed text-ink">{summary}</p>
      <p className="mt-0 mb-1 text-xs font-semibold tracking-wide text-muted uppercase">
        Bagian backend &amp; kebijakan yang belum diterapkan
      </p>
      <ul className="m-0 list-disc space-y-0.5 pl-5 text-xs leading-relaxed text-muted">
        {pendingItems.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </Card>
  );
}
