// Detail UMKM (FR-008, US1, T061): nilai terkini, asal data, revisi, status, verifikasi terakhir
// (WIB), label simulasi, tautan riwayat. Tombol ubah dan ubah status hanya untuk operator.
// Fitur 002 (T052): asal impor, tanda data impor belum lengkap, temuan kualitas, nomor baris sumber,
// dan catatan status bawaan; rincian batch hanya untuk staf (dikirim server sesuai peran).
// Fase 4 (T060): panel "Nilai sumber impor" khusus staf, dimuat dari `import-source` hanya bila
// peran staf; nilai sumber berdampingan dengan nilai terkini dan koreksi pratinjau.
// Fase 8 (T101): visibilitas bagian impor per peran dari `importVisibility.ts`; operator desa tidak
// meminta `import-source` dan tidak melihat rincian batch walau respons memuatnya.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { useToast } from "../../app/ToastProvider";
import { Card } from "../../components/Card";
import { PageHeader } from "../../components/PageHeader";
import { ScaleSummary } from "../../components/ScaleSummary";
import { SimulasiLabel } from "../../components/SimulasiLabel";
import { StateView } from "../../components/StateView";
import { ApiError, apiRequest } from "../../lib/api";
import { formatRupiah, formatWib, formatYesNo } from "../../lib/format";
import { useAuth } from "../auth/AuthProvider";
import { importSourceRows, type ImportSource } from "./importSourceFormat";
import { importDetailVisibility } from "./importVisibility";
import { StatusDialog } from "./StatusDialog";
import { CAPITAL_ORIGIN_LABELS, optionLabel, STATUS_LABELS, type BusinessDetail } from "./types";
import { useFormOptions } from "./useFormOptions";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; business: BusinessDetail };

function ImportSourcePanel({ business, onUnauthenticated }: { business: BusinessDetail; onUnauthenticated: () => void }) {
  const [source, setSource] = useState<ImportSource | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiRequest<ImportSource>(`/api/businesses/${business.id}/import-source`)
      .then((data) => active && setSource(data))
      .catch((err: unknown) => {
        if (!active) return;
        if (err instanceof ApiError && err.kind === "UNAUTHENTICATED") return onUnauthenticated();
        setError(err instanceof ApiError ? err.message : "Gagal memuat nilai sumber impor.");
      });
    return () => {
      active = false;
    };
  }, [business.id, onUnauthenticated]);

  return (
    <section className="card detail-section" aria-labelledby="judul-nilai-sumber">
      <h2 id="judul-nilai-sumber">Nilai sumber impor</h2>
      {error ? <p className="alert alert-error m-3.5">{error}</p> : null}
      {!source && !error ? <p className="m-0 px-3.5 py-2.5 text-sm text-muted">Memuat nilai sumber…</p> : null}
      {source ? (
        <>
          <p className="m-0 px-3.5 py-2.5 text-sm text-muted">
            Sheet {source.sheet_name ?? "—"}, baris {source.row_number}. Nilai sumber tidak pernah diubah; nilai terkini
            dapat berbeda setelah koreksi pratinjau atau perubahan oleh operator.
          </p>
          <div className="p-3.5 pt-0">
            <div className="table-wrap">
              <table className="data-table">
                <caption className="visually-hidden">Nilai sumber dan nilai terkini per atribut</caption>
                <thead>
                  <tr>
                    <th scope="col">Atribut</th>
                    <th scope="col">Nilai sumber</th>
                    <th scope="col">Nilai terkini</th>
                    <th scope="col">Keterangan</th>
                  </tr>
                </thead>
                <tbody>
                  {importSourceRows(source, business).map((row) => (
                    <tr key={row.attribute}>
                      <td data-label="Atribut" className="cell-primary">
                        {row.label}
                        <span className="cell-sub">Kolom {row.column}</span>
                      </td>
                      <td data-label="Nilai sumber">{row.sourceText ?? "—"}</td>
                      <td data-label="Nilai terkini" className={row.differs ? "font-semibold text-ink" : undefined}>
                        {row.currentText ?? "—"}
                      </td>
                      <td data-label="Keterangan">
                        {[row.corrected ? "Dikoreksi saat pratinjau" : null, row.differs ? "Berbeda dari sumber" : null]
                          .filter(Boolean)
                          .join("; ") || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : null}
    </section>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-0.5 border-b border-line-soft px-3.5 py-2 last:border-b-0 md:grid-cols-[14rem_1fr]">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="m-0 [overflow-wrap:anywhere]">{children ?? "—"}</dd>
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
      <section className="mx-auto max-w-[760px]">
        <PageHeader title="Detail usaha" back={back} />
        <StateView state="error" message={load.message} />
      </section>
    );
  }

  const b = load.business;
  const visibility = importDetailVisibility(auth.status === "ready" ? auth.user?.role : null, b.import !== null);
  const options = formOptions.status === "ready" ? formOptions.options : null;
  const label = (key: "annual_sales_bands", code: string | null) => (options ? optionLabel(options[key], code) : code ?? "—");
  const labels = (key: "marketing_channels" | "training_history", codes: string[]) =>
    codes.length === 0 ? "—" : codes.map((c) => (options ? optionLabel(options[key], c) : c)).join(", ");

  return (
    <section className="mx-auto max-w-[760px]">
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

      <Card padding="compact" className="mb-4 grid gap-3 border-l-[5px] border-l-brand">
        <div className="summary-status flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="font-semibold text-muted">Status operasional</span>
          <span className={`status-badge px-3.5 py-1 text-base status-${b.operational_status.toLowerCase()}`}>
            {STATUS_LABELS[b.operational_status]}
          </span>
          {b.import && b.last_verified_at === null ? (
            <span className="text-muted">Status bawaan saat impor, belum diverifikasi</span>
          ) : null}
        </div>
        <dl className="summary-facts m-0 grid grid-cols-1 gap-x-6 gap-y-2 md:grid-cols-2 [&_dt]:text-[0.8125rem] [&_dt]:text-muted [&_dd]:m-0 [&_dd]:font-semibold">
          <div>
            <dt>Revisi</dt>
            <dd className="font-mono tabular-nums">{b.revision}</dd>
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
        <Link className="print:hidden" to={`/umkm/${b.id}/riwayat`}>Lihat riwayat perubahan</Link>
      </Card>

      {b.import ? (
        <section className="card detail-section" aria-labelledby="judul-asal-impor">
          <h2 id="judul-asal-impor">Asal impor</h2>
          {b.import.incomplete ? (
            <p className="notice-warning mx-3.5 my-2.5">
              {isOperator
                ? "Data impor belum lengkap: ada atribut wajib yang kosong. Lengkapi lewat tombol Ubah data."
                : "Data impor belum lengkap: ada atribut wajib yang kosong (dilengkapi oleh operator desa)."}
            </p>
          ) : null}
          <dl className="m-0 bg-surface">
            <Row label="Diimpor">{formatWib(b.import.imported_at)}</Row>
            <Row label="Nomor baris sumber">{b.import.row_number}</Row>
            {visibility.showBatchDetails ? (
              <>
                <Row label="Berkas">{b.import.file_name}</Row>
                <Row label="Sheet">{b.import.sheet_name}</Row>
                <Row label="Diimpor oleh">{b.import.imported_by?.display_name}</Row>
                <Row label="Batch">
                  {b.import.batch_id ? <Link to={`/impor/${b.import.batch_id}`}>Lihat batch impor</Link> : null}
                </Row>
              </>
            ) : null}
          </dl>
          {b.import.findings.length > 0 ? (
            <div className="border-t border-line-soft px-3.5 pb-3 pt-2.5">
              <h3 className="mt-0 mb-1.5 text-[0.9375rem]">Temuan kualitas saat impor</h3>
              <ul className="finding-list m-0 list-disc pl-5">
                {b.import.findings.map((f) => (
                  <li key={`${f.field}-${f.code}`}>{f.message}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      ) : null}

      {visibility.loadImportSource ? <ImportSourcePanel business={b} onUnauthenticated={onUnauthenticated} /> : null}

      <section className="card detail-section">
        <h2>Wilayah</h2>
        <dl className="m-0 bg-surface">
          <Row label="Kecamatan">{b.district_name}</Row>
          <Row label="Desa">{b.village_name}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Identitas pengusaha</h2>
        <dl className="m-0 bg-surface">
          <Row label="Nama pengusaha">{b.owner_name}</Row>
          <Row label="NIK">
            {b.nik ? <span className="font-mono tabular-nums">{b.nik}</span> : null}
          </Row>
          <Row label="Telepon">
            {b.phone ? <span className="font-mono tabular-nums">{b.phone}</span> : null}
          </Row>
          <Row label="Alamat">
            {b.address ? <span className="block max-w-prose text-pretty">{b.address}</span> : null}
          </Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Usaha</h2>
        <dl className="m-0 bg-surface">
          <Row label="Nama usaha">{b.business_name}</Row>
          <Row label="Jenis usaha (teks asli)">{b.business_type_raw}</Row>
          <Row label="Deskripsi produk utama">
            {b.main_product_description ? (
              <span className="block max-w-prose text-pretty">{b.main_product_description}</span>
            ) : null}
          </Row>
          <Row label="Lama usaha">{b.years_operating === null ? null : `${b.years_operating} tahun`}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Ekonomi</h2>
        <dl className="m-0 bg-surface">
          <Row label="Modal (bukan omzet)">
            <span className="font-mono tabular-nums">{formatRupiah(b.capital_idr)}</span>
          </Row>
          {b.capital_origin ? (
            <Row label="Asal modal">{CAPITAL_ORIGIN_LABELS[b.capital_origin] ?? b.capital_origin}</Row>
          ) : null}
          {visibility.showCapitalSourceText && b.capital_source_text ? <Row label="Teks modal di sumber">{b.capital_source_text}</Row> : null}
          <Row label="Kisaran penjualan tahunan">{label("annual_sales_bands", b.annual_sales_band)}</Row>
        </dl>
      </section>

      <section className="card detail-section" aria-labelledby="judul-skala">
        <h2 id="judul-skala">Skala usaha (PP 7/2021)</h2>
        <ScaleSummary scale={b.scale} />
      </section>

      <section className="card detail-section">
        <h2>Legalitas</h2>
        <dl className="m-0 bg-surface">
          <Row label="Memiliki NIB">{formatYesNo(b.has_nib)}</Row>
          <Row label="Nomor NIB">
            {b.nib ? <span className="font-mono tabular-nums">{b.nib}</span> : null}
          </Row>
          <Row label="Memiliki PIRT">{formatYesNo(b.has_pirt)}</Row>
          <Row label="Memiliki sertifikat halal">{formatYesNo(b.has_halal)}</Row>
        </dl>
      </section>

      <section className="card detail-section">
        <h2>Pemasaran dan pembinaan</h2>
        <dl className="m-0 bg-surface">
          <Row label="Saluran pemasaran">{labels("marketing_channels", b.marketing_channels)}</Row>
          <Row label="Riwayat pelatihan">{labels("training_history", b.training_history)}</Row>
        </dl>
      </section>

      <p className="card mt-3.5 mb-0 px-3.5 py-2.5 text-sm text-muted">
        Dicatat {formatWib(b.created_at)}; terakhir diubah {formatWib(b.updated_at)}.
      </p>
    </section>
  );
}
