// Detail pasangan duplikat (T075; contracts 002 §3.3 GET /api/duplicate-pairs/{id}): kedua usaha
// berdampingan, keputusan awal, dan riwayat penandaan. Teks penjelasan operator tidak ditampilkan
// (hanya keberadaannya). Tidak ada tombol gabung atau hapus.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { matchReasonsText, SOURCE_LABELS } from "./duplicateFormat";
import { MarkingDialog } from "./MarkingDialog";
import type { BusinessSummary, DuplicatePairDetail } from "./types";

type LoadState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; pair: DuplicatePairDetail };

function BusinessCard({ title, business }: { title: string; business: BusinessSummary }) {
  return (
    <div className="card">
      <h2>{title}</h2>
      <dl className="detail-list">
        <dt>Nama pengusaha</dt>
        <dd>{business.owner_name ?? "—"}</dd>
        <dt>Nama usaha</dt>
        <dd>{business.business_name ?? "—"}</dd>
        <dt>Jenis usaha (asli)</dt>
        <dd>{business.business_type_raw ?? "—"}</dd>
        <dt>Asal data</dt>
        <dd>{business.data_origin}</dd>
      </dl>
      <Link to={`/umkm/${business.id}`}>Buka detail usaha</Link>
    </div>
  );
}

export function DuplicatePairPage() {
  const { id } = useParams();
  const { onUnauthenticated } = useAuth();
  const { showToast } = useToast();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [marking, setMarking] = useState(false);

  const fetchPair = useCallback(() => {
    setLoad({ status: "loading" });
    apiRequest<DuplicatePairDetail>(`/api/duplicate-pairs/${id}`)
      .then((pair) => setLoad({ status: "ready", pair }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat pasangan." });
      });
  }, [id, onUnauthenticated]);

  useEffect(fetchPair, [fetchPair]);

  if (load.status === "loading") return <StateView state="loading" message="Memuat pasangan duplikat…" />;
  if (load.status === "error") return <StateView state="error" message={load.message} onRetry={fetchPair} />;
  const { pair } = load;

  return (
    <section className="page">
      <PageHeader
        title="Pasangan duplikat"
        description={`${pair.village.name ?? pair.village.code}, ${pair.village.district_name ?? pair.village.district_code} · ${SOURCE_LABELS[pair.source]}`}
        actions={
          <Link className="button button-secondary" to="/duplikat">
            Kembali ke antrean
          </Link>
        }
      />
      <div className="card">
        <p>
          <strong>Alasan cocok:</strong> {matchReasonsText(pair.match_reasons)}
        </p>
        <p>
          <strong>Keputusan awal:</strong> dilanjutkan sebagai usaha terpisah pada {formatWib(pair.decided_at)}
          {pair.continue_reason_label ? ` (${pair.continue_reason_label})` : ""}.
          {pair.has_operator_explanation ? " Operator menyertakan penjelasan (tidak ditampilkan di antrean)." : ""}
        </p>
        <p>
          <strong>Status penandaan:</strong> {pair.staff_status_label} (versi {pair.staff_status_version})
        </p>
        <p className="muted">Penandaan hanya mencatat penilaian staf. Kedua usaha tetap ada dan tidak digabung.</p>
        {!marking ? (
          <button type="button" onClick={() => setMarking(true)}>
            Tandai pasangan
          </button>
        ) : null}
      </div>
      {marking ? (
        <MarkingDialog
          pair={pair}
          onMarked={(updated) => {
            setMarking(false);
            setLoad({ status: "ready", pair: updated });
            showToast("Penandaan tersimpan.", "success");
          }}
          onConflict={() => {
            setMarking(false);
            fetchPair();
          }}
          onClose={() => setMarking(false)}
          onUnauthenticated={onUnauthenticated}
        />
      ) : null}
      <div className="pair-grid">
        <BusinessCard title="Usaha" business={pair.business} />
        <BusinessCard title="Kandidat" business={pair.candidate} />
      </div>
      <div className="card">
        <h2>Riwayat penandaan</h2>
        {pair.markings.length === 0 ? (
          <p className="muted">Belum ada penandaan.</p>
        ) : (
          <ol className="finding-list">
            {pair.markings.map((m) => (
              <li key={m.version}>
                Versi {m.version}: <strong>{m.status_label}</strong> — {m.reason_label ?? m.reason} oleh{" "}
                {m.decided_by.display_name}, {formatWib(m.decided_at)}
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
