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
      <section className="mx-auto max-w-[760px]">
        <PageHeader title="Riwayat perubahan" back={back} />
        <StateView state="loading" message="Memuat riwayat perubahan…" />
      </section>
    );
  }

  if (load.status === "error") {
    return (
      <section className="mx-auto max-w-[760px]">
        <PageHeader title="Riwayat perubahan" back={back} />
        <StateView state="error" message={load.message} onRetry={fetchHistory} />
      </section>
    );
  }

  if (load.items.length === 0) {
    return (
      <section className="mx-auto max-w-[760px]">
        <PageHeader title="Riwayat perubahan" back={back} />
        <StateView state="empty" message="Belum ada riwayat perubahan untuk usaha ini." />
      </section>
    );
  }

  return (
    <section className="mx-auto max-w-[760px]">
      <PageHeader
        title="Riwayat perubahan"
        back={back}
        description="Identitas pribadi, nomor NIB, dan teks bebas ditampilkan hanya sebagai penanda perubahan."
      />
      <ol className="audit-list m-0 grid list-none gap-3 p-0">
        {load.items.map((item) => (
          <li key={item.id} className="card audit-item grid gap-2 px-4 py-3.5">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <strong>{item.action_label}</strong>
                <span className="rounded-full border border-[#c7d2fe] bg-brand-soft px-2 py-0.5 text-[0.8125rem] font-semibold text-brand-dark">
                  {formatRevisionStep(item.revision_before, item.revision_after)}
                </span>
              </div>
              <time className="text-sm text-muted" dateTime={item.occurred_at}>
                {formatWib(item.occurred_at)}
              </time>
            </div>
            <dl className="m-0 flex flex-wrap gap-x-6 gap-y-1.5 text-sm">
              <div className="flex gap-1.5">
                <dt className="text-muted">Pelaku</dt>
                <dd className="m-0 font-semibold">{item.actor.display_name}</dd>
              </div>
              {item.reason_label ? (
                <div className="flex gap-1.5">
                  <dt className="text-muted">Alasan</dt>
                  <dd className="m-0 font-semibold">{item.reason_label}</dd>
                </div>
              ) : null}
            </dl>
            {item.changes.length === 0 ? (
              <p className="m-0 border-t border-line-soft pt-2 text-sm text-muted">
                Tidak ada perubahan atribut tercatat.
              </p>
            ) : (
              <ul className="m-0 grid list-disc gap-1 border-t border-line-soft pt-2 pl-5 [overflow-wrap:anywhere]">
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
