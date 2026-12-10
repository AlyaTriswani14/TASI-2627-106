// Detail KBLI 2025 (fitur 003 T061; FR-010–FR-012; R6, KT-131).
// Kepala tingkat/kode/judul, uraian lengkap, halaman buku/PDF BPS, versi kamus, panel Struktur
// Klasifikasi, dan catatan bahwa informasi perizinan/risiko bukan bagian prototipe.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { fetchKbliDetail } from "./api";
import { ClassificationPath } from "./ClassificationPath";
import { PDF_STATUS_LABELS, formatPageRef, levelLabel } from "./kbliFormat";
import type { KbliDetail } from "./types";

export const KBLI_NOT_FOUND_MESSAGE = "Kode tidak ditemukan pada KBLI 2025.";
const BACK = { to: "/referensi/kbli", label: "Penjelajah KBLI 2025" };

type Load = { status: "loading" } | { status: "not-found" } | { status: "error"; message: string } | { status: "ready"; data: KbliDetail };

export function KbliDetailPage() {
  const { kode = "" } = useParams();
  const { onUnauthenticated } = useAuth();
  const [load, setLoad] = useState<Load>({ status: "loading" });

  const fetchDetail = useCallback(() => {
    setLoad({ status: "loading" });
    const controller = new AbortController();
    fetchKbliDetail(kode, controller.signal)
      .then((data) => setLoad({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        if (error instanceof ApiError && error.kind === "KBLI_NOT_FOUND") return setLoad({ status: "not-found" });
        setLoad({ status: "error", message: error instanceof Error ? error.message : "Gagal memuat detail KBLI." });
      });
    return () => controller.abort();
  }, [kode, onUnauthenticated]);

  useEffect(fetchDetail, [fetchDetail]);

  if (load.status === "loading") return <StateView state="loading" message="Memuat detail KBLI 2025…" />;
  if (load.status === "error") return <StateView state="error" message={load.message} onRetry={fetchDetail} />;
  if (load.status === "not-found") {
    // 404 tanpa saran kode lain (kontrak §2.4).
    return (
      <section className="page">
        <div className="state-view state-error" role="alert">
          <p>{KBLI_NOT_FOUND_MESSAGE}</p>
          <Link to={BACK.to}>Kembali ke penjelajah KBLI 2025</Link>
        </div>
      </section>
    );
  }

  const { entry, path, children, version } = load.data;
  return (
    <section className="page kbli-detail">
      <PageHeader
        title={`${entry.code} — ${entry.title}`}
        back={BACK}
        description={<span className="kbli-level">{levelLabel(entry.level)}</span>}
      />

      <section className="card detail-section" aria-labelledby="kbli-description-title">
        <h2 id="kbli-description-title">Uraian</h2>
        <p className="kbli-description">{entry.description || "Tidak ada uraian pada kamus."}</p>
      </section>

      <ClassificationPath path={path} childNodes={children} level={entry.level} />

      <section className="card detail-section" aria-labelledby="kbli-source-title">
        <h2 id="kbli-source-title">Sumber</h2>
        <dl className="kbli-facts">
          <div>
            <dt>Halaman publikasi BPS</dt>
            <dd>{formatPageRef(entry.book_page, entry.pdf_page)}</dd>
          </div>
          <div>
            <dt>Versi kamus</dt>
            <dd>
              {version.version_label} — {version.publication}
            </dd>
          </div>
          <div>
            <dt>Pencocokan PDF</dt>
            <dd>{PDF_STATUS_LABELS[version.pdf_match_status]}</dd>
          </div>
        </dl>
      </section>

      <p className="card detail-footnote kbli-note">
        Informasi perizinan berusaha, tingkat risiko, PB UMKU, dan konversi dari KBLI 2020 bukan bagian
        prototipe ini dan tidak ditampilkan. Halaman ini hanya rujukan klasifikasi, bukan layanan OSS.
      </p>
    </section>
  );
}
