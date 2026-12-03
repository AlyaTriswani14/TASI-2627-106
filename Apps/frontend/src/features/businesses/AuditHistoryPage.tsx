// Halaman riwayat audit usaha (FR-027–FR-029, US3, T071): aktor, waktu WIB, tindakan, revisi,
// perubahan allowlist, penanda "berubah" untuk identitas/NIB/teks bebas, dan label alasan.
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { formatAuditValue, formatRevisionStep, isMaskedChange } from "./auditFormat";
import type { AuditEvent, AuditEventList } from "./types";
import { useFormOptions } from "./useFormOptions";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: AuditEvent[] };

export function AuditHistoryPage() {
  const { id = "" } = useParams();
  const { onUnauthenticated } = useAuth();
  const formOptions = useFormOptions();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });

  const fetchHistory = useCallback(() => {
    setLoad({ status: "loading" });
    apiRequest<AuditEventList>(`/api/businesses/${id}/audit-events`)
      .then((data) => setLoad({ status: "ready", items: data.items }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({
          status: "error",
          message: error instanceof ApiError ? error.message : "Gagal memuat riwayat perubahan.",
        });
      });
  }, [id, onUnauthenticated]);

  useEffect(fetchHistory, [fetchHistory]);

  const back = { to: `/umkm/${id}`, label: "Kembali ke detail usaha" };
  const options = formOptions.status === "ready" ? formOptions.options : null;

  if (load.status === "loading") {
    return (
      <section className="page-narrow">
        <PageHeader title="Riwayat perubahan" back={back} />
        <StateView state="loading" message="Memuat riwayat perubahan…" />
      </section>
    );
  }

  if (load.status === "error") {
    return (
      <section className="page-narrow">
        <PageHeader title="Riwayat perubahan" back={back} />
        <StateView state="error" message={load.message} onRetry={fetchHistory} />
      </section>
    );
  }

  if (load.items.length === 0) {
    return (
      <section className="page-narrow">
        <PageHeader title="Riwayat perubahan" back={back} />
        <StateView state="empty" message="Belum ada riwayat perubahan untuk usaha ini." />
      </section>
    );
  }

  return (
    <section className="page-narrow">
      <PageHeader
        title="Riwayat perubahan"
        back={back}
        description="Identitas pribadi, nomor NIB, dan teks bebas ditampilkan hanya sebagai penanda perubahan."
      />
      <ol className="audit-list">
        {load.items.map((item) => (
          <li key={item.id} className="card audit-item">
            <div className="audit-item-header">
              <div className="audit-item-title">
                <strong>{item.action_label}</strong>
                <span className="audit-rev">{formatRevisionStep(item.revision_before, item.revision_after)}</span>
              </div>
              <time className="muted" dateTime={item.occurred_at}>
                {formatWib(item.occurred_at)}
              </time>
            </div>
            <dl className="audit-meta">
              <div>
                <dt>Pelaku</dt>
                <dd>{item.actor.display_name}</dd>
              </div>
              {item.reason_label ? (
                <div>
                  <dt>Alasan</dt>
                  <dd>{item.reason_label}</dd>
                </div>
              ) : null}
            </dl>
            {item.changes.length === 0 ? (
              <p className="muted audit-empty-changes">Tidak ada perubahan atribut tercatat.</p>
            ) : (
              <ul className="audit-changes">
                {item.changes.map((ch) => (
                  <li key={ch.field}>
                    <strong>{ch.field_label}:</strong>{" "}
                    {isMaskedChange(ch)
                      ? "berubah"
                      : `${formatAuditValue(ch.field, ch.old, options)} → ${formatAuditValue(ch.field, ch.new, options)}`}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
