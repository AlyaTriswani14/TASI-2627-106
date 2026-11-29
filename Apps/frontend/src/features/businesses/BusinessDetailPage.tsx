// Detail UMKM (FR-008, US1, T061): nilai terkini, asal data, revisi, status, verifikasi terakhir
// (WIB), label simulasi, tautan riwayat. Tombol ubah dan ubah status hanya untuk operator.
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router";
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
  const { state: auth, onUnauthenticated } = useAuth();
  const isOperator = auth.status === "ready" && auth.user?.role === "OPERATOR_DESA";
  const formOptions = useFormOptions();
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [showStatus, setShowStatus] = useState(false);
  const [notice, setNotice] = useState<string | null>(
    (location.state as { notice?: string } | null)?.notice ?? null,
  );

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

  if (load.status === "loading") return <StateView state="loading" />;
  if (load.status === "error") {
    return (
      <section>
        <StateView state="error" message={load.message} />
        <p>
          <Link to="/umkm">Kembali ke daftar</Link>
        </p>
      </section>
    );
  }

  const b = load.business;
  const options = formOptions.status === "ready" ? formOptions.options : null;
  const label = (key: "annual_sales_bands", code: string | null) => (options ? optionLabel(options[key], code) : code ?? "—");
  const labels = (key: "marketing_channels" | "training_history", codes: string[]) =>
    codes.length === 0 ? "—" : codes.map((c) => (options ? optionLabel(options[key], c) : c)).join(", ");

  return (
    <section>
      <p>
        <Link to="/umkm">← Daftar UMKM</Link>
      </p>
      <div className="page-head">
        <h1>{b.business_name ?? "(tanpa nama usaha)"}</h1>
        {isOperator ? (
          <div className="actions">
            <Link className="button" to={`/umkm/${b.id}/ubah`}>
              Ubah data
            </Link>
            <button type="button" className="button-secondary" onClick={() => setShowStatus(true)} disabled={!options}>
              Ubah status
            </button>
          </div>
        ) : null}
      </div>

      {notice ? (
        <p className="notice" role="status">
          {notice}
        </p>
      ) : null}

      {showStatus && options ? (
        <StatusDialog
          business={b}
          options={options}
          onClose={() => setShowStatus(false)}
          onUnauthenticated={onUnauthenticated}
          onChanged={(updated) => {
            setLoad({ status: "ready", business: updated });
            setShowStatus(false);
            setNotice(`Status diubah menjadi ${STATUS_LABELS[updated.operational_status]} (revisi ${updated.revision}).`);
          }}
        />
      ) : null}

      <div className="detail-summary">
        <span className={`status-badge status-${b.operational_status.toLowerCase()}`}>
          {STATUS_LABELS[b.operational_status]}
        </span>
        <span>Revisi {b.revision}</span>
        <span>Asal data: {b.data_origin_label}</span>
        <SimulasiLabel />
      </div>
      <dl className="detail-list">
        <Row label="Verifikasi terakhir">
          {formatWib(b.last_verified_at)}
          {b.verified_by ? ` oleh ${b.verified_by.display_name}` : ""}
        </Row>
        <Row label="Riwayat perubahan">
          <Link to={`/umkm/${b.id}/riwayat`}>Lihat riwayat audit</Link>
        </Row>
      </dl>

      <h2>Wilayah</h2>
      <dl className="detail-list">
        <Row label="Kecamatan">{b.district_name}</Row>
        <Row label="Desa">{b.village_name}</Row>
      </dl>

      <h2>Identitas pengusaha</h2>
      <dl className="detail-list">
        <Row label="Nama pengusaha">{b.owner_name}</Row>
        <Row label="NIK">{b.nik}</Row>
        <Row label="Telepon">{b.phone}</Row>
        <Row label="Alamat">{b.address}</Row>
      </dl>

      <h2>Usaha</h2>
      <dl className="detail-list">
        <Row label="Nama usaha">{b.business_name}</Row>
        <Row label="Jenis usaha (teks asli)">{b.business_type_raw}</Row>
        <Row label="Deskripsi produk utama">{b.main_product_description}</Row>
        <Row label="Lama usaha">{b.years_operating === null ? null : `${b.years_operating} tahun`}</Row>
      </dl>

      <h2>Ekonomi</h2>
      <dl className="detail-list">
        <Row label="Modal (bukan omzet)">{formatRupiah(b.capital_idr)}</Row>
        <Row label="Kisaran penjualan tahunan">{label("annual_sales_bands", b.annual_sales_band)}</Row>
      </dl>

      <h2>Legalitas</h2>
      <dl className="detail-list">
        <Row label="Memiliki NIB">{formatYesNo(b.has_nib)}</Row>
        <Row label="Nomor NIB">{b.nib}</Row>
        <Row label="Memiliki PIRT">{formatYesNo(b.has_pirt)}</Row>
        <Row label="Memiliki sertifikat halal">{formatYesNo(b.has_halal)}</Row>
      </dl>

      <h2>Pemasaran dan pembinaan</h2>
      <dl className="detail-list">
        <Row label="Saluran pemasaran">{labels("marketing_channels", b.marketing_channels)}</Row>
        <Row label="Riwayat pelatihan">{labels("training_history", b.training_history)}</Row>
      </dl>
      <p className="muted">
        Dicatat {formatWib(b.created_at)}; terakhir diubah {formatWib(b.updated_at)}.
      </p>
    </section>
  );
}
