// Detail pasangan duplikat (T075; contracts 002 §3.3 GET /api/duplicate-pairs/{id}): kedua usaha
// berdampingan, keputusan awal, dan riwayat penandaan. Teks penjelasan operator tidak ditampilkan
// (hanya keberadaannya). Tidak ada tombol gabung atau hapus.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { Card } from "../../components/Card";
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
    <Card as="section" padding="none" className="overflow-hidden">
      <h2 className="m-0 border-b border-line-soft bg-slate-50 px-4 py-3 text-base font-bold">{title}</h2>
      <dl className="m-0 divide-y divide-line-soft px-4 text-sm">
        <div className="grid grid-cols-1 gap-0.5 py-2.5 sm:grid-cols-[9.5rem_1fr] sm:gap-2">
          <dt className="text-muted">Nama pengusaha</dt>
          <dd className="m-0 font-medium text-ink [overflow-wrap:anywhere]">{business.owner_name ?? "—"}</dd>
        </div>
        <div className="grid grid-cols-1 gap-0.5 py-2.5 sm:grid-cols-[9.5rem_1fr] sm:gap-2">
          <dt className="text-muted">Nama usaha</dt>
          <dd className="m-0 font-medium text-ink [overflow-wrap:anywhere]">{business.business_name ?? "—"}</dd>
        </div>
        <div className="grid grid-cols-1 gap-0.5 py-2.5 sm:grid-cols-[9.5rem_1fr] sm:gap-2">
          <dt className="text-muted">Jenis usaha (asli)</dt>
          <dd className="m-0 font-medium text-ink [overflow-wrap:anywhere]">{business.business_type_raw ?? "—"}</dd>
        </div>
        <div className="grid grid-cols-1 gap-0.5 py-2.5 sm:grid-cols-[9.5rem_1fr] sm:gap-2">
          <dt className="text-muted">Asal data</dt>
          <dd className="m-0 font-medium text-ink [overflow-wrap:anywhere]">{business.data_origin}</dd>
        </div>
      </dl>
      <div className="border-t border-line-soft bg-slate-50/60 px-4 py-2.5">
        <Link className="inline-flex min-h-11 items-center font-semibold" to={`/umkm/${business.id}`}>
          Buka detail usaha
        </Link>
      </div>
    </Card>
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
    <section className="mx-auto max-w-[1120px]">
      <PageHeader
        title="Pasangan duplikat"
        description={`${pair.village.name ?? pair.village.code}, ${pair.village.district_name ?? pair.village.district_code} · ${SOURCE_LABELS[pair.source]}`}
        actions={
          <Link className="button button-secondary" to="/duplikat">
            Kembali ke antrean
          </Link>
        }
      />
      <Card className="mb-4 space-y-2.5">
        <p className="m-0">
          <strong>Alasan cocok:</strong> {matchReasonsText(pair.match_reasons)}
        </p>
        <p className="m-0">
          <strong>Keputusan awal:</strong> dilanjutkan sebagai usaha terpisah pada {formatWib(pair.decided_at)}
          {pair.continue_reason_label ? ` (${pair.continue_reason_label})` : ""}.
          {pair.has_operator_explanation ? " Operator menyertakan penjelasan (tidak ditampilkan di antrean)." : ""}
        </p>
        <p className="m-0">
          <strong>Status penandaan:</strong> {pair.staff_status_label} (versi {pair.staff_status_version})
        </p>
        <p className="m-0 text-sm text-muted">
          Penandaan hanya mencatat penilaian staf. Kedua usaha tetap ada dan tidak digabung.
        </p>
        {!marking ? (
          <div className="pt-1">
            <button type="button" onClick={() => setMarking(true)}>
              Tandai pasangan
            </button>
          </div>
        ) : null}
      </Card>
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
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <BusinessCard title="Usaha" business={pair.business} />
        <BusinessCard title="Kandidat" business={pair.candidate} />
      </div>
      <Card as="section">
        <h2 className="mt-0 mb-2.5 text-base font-bold">Riwayat penandaan</h2>
        {pair.markings.length === 0 ? (
          <p className="m-0 text-muted">Belum ada penandaan.</p>
        ) : (
          <ol className="finding-list m-0 grid list-decimal gap-1.5 pl-5">
            {pair.markings.map((m) => (
              <li key={m.version}>
                Versi {m.version}: <strong>{m.status_label}</strong> — {m.reason_label ?? m.reason} oleh{" "}
                {m.decided_by.display_name}, {formatWib(m.decided_at)}
              </li>
            ))}
          </ol>
        )}
      </Card>
    </section>
  );
}
