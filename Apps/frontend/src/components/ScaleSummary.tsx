// Skala usaha per kriteria (FR-025, FR-028; US5-5, US5-7). Dua baris terpisah, alasan bila belum
// dapat ditentukan, versi aturan, label contoh, dan catatan tanah/bangunan. Tidak ada skala tunggal.
// Mode ringkas dipakai pada daftar usaha.
import { scaleCompactText, scaleRuleText, scaleSummaryLines, type ScaleResult } from "./scaleFormat";

interface Props {
  scale: ScaleResult | null;
  compact?: boolean;
}

export function ScaleSummary({ scale, compact = false }: Props) {
  if (compact) {
    return <span className="scale-compact">{scaleCompactText(scale)}</span>;
  }
  if (!scale) {
    return <p className="muted">Skala belum dihitung untuk usaha ini.</p>;
  }
  return (
    <div className="scale-summary">
      <dl className="detail-list">
        {scaleSummaryLines(scale).map((line) => (
          <div key={line.label} className="detail-row">
            <dt>{line.label}</dt>
            <dd>{line.text}</dd>
          </div>
        ))}
      </dl>
      <p className="muted scale-rule">
        {scaleRuleText(scale)}. Skala tunggal belum ditetapkan (menunggu keputusan dinas).
      </p>
      <p className="muted scale-note">{scale.note}</p>
    </div>
  );
}
