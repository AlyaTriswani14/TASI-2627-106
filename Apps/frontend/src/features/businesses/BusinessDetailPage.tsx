// Detail UMKM (FR-008, US1, T061): nilai terkini, asal data, revisi, status, verifikasi terakhir
// (WIB), label simulasi, tautan riwayat. Tombol ubah dan ubah status hanya untuk operator.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { PageHeader } from "../../components/PageHeader";
import { SimulasiLabel } from "../../components/SimulasiLabel";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatRupiah, formatWib, formatYesNo } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { StatusDialog } from "./StatusDialog";
import { optionLabel, STATUS_LABELS, type BusinessDetail } from "./types";
import { useFormOptions } from "./useFormOptions";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; business: BusinessDetail };

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="detail-row">
      <dt>{label}</dt>
      <dd>{children ?? "—"}</dd>
    </div>
  );
}

export function BusinessDetailPage() {
  const { id = "" } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { state: auth, onUnauthenticated } = useAuth();
  const isOperator = auth.status === "ready" && auth.user?.role === "OPERATOR_DESA";
  const formOptions = useFormOptions();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [showStatus, setShowStatus] = useState(false);
  const handledNoticeKeyRef = useRef<string | null>(null);

  useEffect(() => {
    const pendingNotice = (location.state as { notice?: string } | null)?.notice;
    if (pendingNotice && handledNoticeKeyRef.current !== location.key) {
      handledNoticeKeyRef.current = location.key;
      showToast(pendingNotice, "success");
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.key, location.pathname, location.state, navigate, showToast]);

  const fetchDetail = useCallback(() => {
    setLoad({ status: "loading" });
    apiRequest<BusinessDetail>(`/api/businesses/${id}`)
      .then((business) => setLoad({ status: "ready", business }))
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setLoad({ status: "error", message: error instanceof ApiError ? error.message : "Gagal memuat data." });
      });
  }, [id, onUnauthenticated]);

  useEffect(fetchDetail, [fetchDetail]);

  const back = { to: "/umkm", label: "Kembali ke daftar usaha" };
  if (load.status === "loading") return <StateView state="loading" message="Memuat data usaha…" />;
  if (load.status === "error") {
    return (
      <section className="page-narrow">
        <PageHeader title="Detail usaha" back={back} />
        <StateView state="error" message={load.message} />
      </section>
    );
  }

  const b = load.business;
  const options = formOptions.status === "ready" ? formOptions.options : null;
  const label = (key: "annual_sales_bands", code: string | null) => (options ? optionLabel(options[key], code) : code ?? "—");
  const labels = (key: "marketing_channels" | "training_history", codes: string[]) =>
    codes.length === 0 ? "—" : codes.map((c) => (options ? optionLabel(options[key], c) : c)).join(", ");

  return (
    <section className="page-narrow">
      <PageHeader
        title={b.business_name ?? "(tanpa nama usaha)"}
        back={back}
        description={`${b.village_name}, ${b.district_name}`}
        actions={
          isOperator ? (
            <>
              <Link className="button" to={`/umkm/${b.id}/ubah`}>
                Ubah data
              </Link>
              <button
                type="button"
                className="button-secondary"
                onClick={() => setShowStatus(true)}
                disabled={!options || showStatus}
              >
                Ubah status
              </button>
            </>
          ) : null
        }
      />

      {showStatus && options ? (
        <StatusDialog
          business={b}
          options={options}
          onClose={() => setShowStatus(false)}
          onUnauthenticated={onUnauthenticated}
          onChanged={(updated) => {
            setLoad({ status: "ready", business: updated });
            setShowStatus(false);
            showToast(`Status diubah menjadi ${STATUS_LABELS[updated.operational_status]}.`, "success");
          }}
        />
      ) : null}

      <div className="card summary-card">
        <div className="summary-status">
          <span className="summary-label">Status operasional</span>
          <span className={`status-badge status-badge-large status-${b.operational_status.toLowerCase()}`}>
            {STATUS_LABELS[b.operational_status]}
          </span>
        </div>
        <dl className="summary-facts">
          <div>
            <dt>Revisi</dt>
            <dd>{b.revision}</dd>
          </div>
          <div>
            <dt>Asal data</dt>
            <dd>{b.data_origin_label}</dd>
          </div>
          <div>
            <dt>Verifikasi terakhir</dt>
            <dd>
              {formatWib(b.last_verified_at)}
              {b.verified_by ? ` oleh ${b.verified_by.display_name}` : ""}
            </dd>
          </div>
          <div>
            <dt>Standardisasi</dt>
            <dd>
              <SimulasiLabel />
            </dd>
          </div>
        </dl>
        <Link to={`/umkm/${b.id}/riwayat`}>Lihat riwayat perubahan</Link>
      </div>

      <section className="card detail-section">
        <h2>Wilayah</h2>
        <dl className="detail-list">
          <Row label="Kecamatan">{b.district_name}</Row>
          <Row label="Desa">{b.village_name}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Identitas pengusaha</h2>
        <dl className="detail-list">
          <Row label="Nama pengusaha">{b.owner_name}</Row>
          <Row label="NIK">{b.nik}</Row>
          <Row label="Telepon">{b.phone}</Row>
          <Row label="Alamat">{b.address}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Usaha</h2>
        <dl className="detail-list">
          <Row label="Nama usaha">{b.business_name}</Row>
          <Row label="Jenis usaha (teks asli)">{b.business_type_raw}</Row>
          <Row label="Deskripsi produk utama">{b.main_product_description}</Row>
          <Row label="Lama usaha">{b.years_operating === null ? null : `${b.years_operating} tahun`}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Ekonomi</h2>
        <dl className="detail-list">
          <Row label="Modal (bukan omzet)">{formatRupiah(b.capital_idr)}</Row>
          <Row label="Kisaran penjualan tahunan">{label("annual_sales_bands", b.annual_sales_band)}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Legalitas</h2>
        <dl className="detail-list">
          <Row label="Memiliki NIB">{formatYesNo(b.has_nib)}</Row>
          <Row label="Nomor NIB">{b.nib}</Row>
          <Row label="Memiliki PIRT">{formatYesNo(b.has_pirt)}</Row>
          <Row label="Memiliki sertifikat halal">{formatYesNo(b.has_halal)}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Pemasaran dan pembinaan</h2>
        <dl className="detail-list">
          <Row label="Saluran pemasaran">{labels("marketing_channels", b.marketing_channels)}</Row>
          <Row label="Riwayat pelatihan">{labels("training_history", b.training_history)}</Row>
        </dl>
      </section>

      <p className="card detail-footnote muted">
        Dicatat {formatWib(b.created_at)}; terakhir diubah {formatWib(b.updated_at)}.
      </p>
    </section>
  );
}
