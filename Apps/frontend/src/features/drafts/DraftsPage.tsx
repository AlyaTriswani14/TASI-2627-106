// Daftar draf milik operator saat ini (FR-030, US4, T087): lanjutkan ke formulir atau buang.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import type { DraftList, DraftListItem } from "../businesses/types";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: DraftListItem[] };

export function DraftsPage() {
  const { state: auth, onUnauthenticated } = useAuth();
  const { showToast } = useToast();
  const user = auth.status === "ready" ? auth.user : null;
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const fetchDrafts = useCallback(() => {
    setLoad({ status: "loading" });
    apiRequest<DraftList>("/api/drafts")
      .then((data) => setLoad({ status: "ready", items: data.items }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({
          status: "error",
          message: error instanceof ApiError ? error.message : "Gagal memuat daftar draf.",
        });
      });
  }, [onUnauthenticated]);

  useEffect(() => {
    if (user?.role === "OPERATOR_DESA" && user.village) fetchDrafts();
  }, [user, fetchDrafts]);

  if (user?.role !== "OPERATOR_DESA" || !user.village) {
    return <StateView state="error" message="Peran Anda tidak memiliki akses ke halaman atau tindakan ini." />;
  }

  async function handleDelete(item: DraftListItem) {
    setDeletingId(item.id);
    try {
      await apiRequest(`/api/drafts/${item.id}`, { method: "DELETE" });
      setLoad((current) =>
        current.status === "ready"
          ? { status: "ready", items: current.items.filter((d) => d.id !== item.id) }
          : current,
      );
      showToast("Draf berhasil dibuang.", "success");
    } catch (error: unknown) {
      if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
      showToast(error instanceof ApiError ? error.message : "Gagal membuang draf.", "error");
    } finally {
      setDeletingId(null);
    }
  }

  const resumeUrl = (item: DraftListItem) =>
    item.business_id ? `/umkm/${item.business_id}/ubah?draftId=${item.id}` : `/umkm/baru?draftId=${item.id}`;

  return (
    <section className="mx-auto max-w-[760px]">
      <PageHeader
        title="Draf tersimpan"
        back={{ to: "/umkm", label: "Kembali ke daftar usaha" }}
        description="Draf hanya terlihat oleh Anda dan belum masuk daftar UMKM."
        actions={
          <Link className="button" to="/umkm/baru">
            <span aria-hidden="true">+</span> Tambah usaha
          </Link>
        }
      />

      {load.status === "loading" ? <StateView state="loading" message="Memuat draf…" /> : null}
      {load.status === "error" ? <StateView state="error" message={load.message} onRetry={fetchDrafts} /> : null}
      {load.status === "ready" && load.items.length === 0 ? (
        <StateView state="empty" message="Belum ada draf tersimpan." />
      ) : null}

      {load.status === "ready" && load.items.length > 0 ? (
        <ul className="m-0 grid list-none gap-3 p-0">
          {load.items.map((item) => (
            <li key={item.id} className="card flex flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3.5">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <strong>{item.label}</strong>
                  <span className="simulasi-label">
                    {item.business_id ? "Draf perubahan" : "Draf usaha baru"}
                  </span>
                </div>
                <p className="mt-1 mb-0 text-sm text-muted">
                  Diperbarui {formatWib(item.updated_at)} · Revisi draf {item.revision}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link className="button" to={resumeUrl(item)}>
                  Lanjutkan
                </Link>
                <button
                  type="button"
                  className="button-secondary"
                  disabled={deletingId === item.id}
                  onClick={() => void handleDelete(item)}
                >
                  {deletingId === item.id ? "Membuang…" : "Buang draf"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
