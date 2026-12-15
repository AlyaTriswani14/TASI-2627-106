// Skala usaha per kriteria (FR-025, FR-028; US5-5, US5-7). Dua baris terpisah, alasan bila belum
// dapat ditentukan, versi aturan, label contoh, dan catatan tanah/bangunan. Tidak ada skala tunggal.
// Mode ringkas dipakai pada daftar usaha.
import { scaleCompactText, scaleRuleText, scaleSummaryLines, type ScaleResult } from "./scaleFormat";

interface Props {
  scale: ScaleResult | null;
  compact?: boolean;
  stacked?: boolean;
}

export function ScaleSummary({ scale, compact = false, stacked = false }: Props) {
  if (compact) {
    return <span className="text-sm">{scaleCompactText(scale)}</span>;
  }
  if (!scale) {
    return <p className="m-0 px-3.5 py-2.5 text-muted">Skala belum dihitung untuk usaha ini.</p>;
  }
  return (
    <div className="scale-summary">
      <dl className="m-0 bg-surface">
        {scaleSummaryLines(scale).map((line) => (
          <div
            key={line.label}
            className={`grid grid-cols-1 gap-0.5 border-b border-line-soft px-3.5 py-2 last:border-b-0 ${
              stacked ? "" : "md:grid-cols-[14rem_1fr]"
            }`}
          >
            <dt className="text-sm text-muted">{line.label}</dt>
            <dd className="m-0 text-sm font-medium text-ink [overflow-wrap:anywhere]">{line.text}</dd>
          </div>
        ))}
      </dl>
      <p className="scale-rule text-muted">
        {scaleRuleText(scale)}. Skala tunggal belum ditetapkan (menunggu keputusan dinas).
      </p>
      <p className="scale-note text-muted">{scale.note}</p>
    </div>
  );
}
