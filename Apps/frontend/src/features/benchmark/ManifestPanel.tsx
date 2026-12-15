// Panel daftar berkas manifest lokal dan pendaftaran manifest (fitur 003 T114; FR-045, kontrak §3.2).
// Tidak ada unggah berkas dari peramban; berkas hanya dibaca dari direktori lokal server.
import { useState } from "react";
import { Card } from "../../components/Card";
import { ApiError } from "../../lib/api";
import { formatWib } from "../../lib/format";
import { registerManifest } from "./api";
import { shortSha } from "./benchmarkFormat";
import type {
  AvailableManifestItem,
  DevManifest,
  ManifestKind,
  ManifestViolation,
} from "./types";

interface ManifestPanelProps {
  available: AvailableManifestItem[];
  registered: DevManifest[];
  onRegistered: () => void;
  onUnauthenticated: () => void;
}

const WARNING_LABELS: Record<string, string> = {
  DAFTAR_ID_UJI_BELUM_ADA: "Daftar ID uji belum didaftarkan",
  JUMLAH_MANIFEST_BUKAN_100: "Jumlah record bukan 100 (ditolak pada mode research)",
};

function defaultKindFor(filename: string): ManifestKind {
  return filename.startsWith("daftar_id_uji") ? "DAFTAR_ID_UJI" : "PENGEMBANGAN";
}

export function ManifestPanel({
  available,
  registered,
  onRegistered,
  onUnauthenticated,
}: ManifestPanelProps) {
  const [kinds, setKinds] = useState<Record<string, ManifestKind>>({});
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [violations, setViolations] = useState<ManifestViolation[]>([]);
  const [idemKeys, setIdemKeys] = useState<Record<string, string>>({});

  async function handleRegister(item: AvailableManifestItem) {
    const itemKey = `${item.directory}/${item.filename}`;
    const kind = kinds[itemKey] ?? defaultKindFor(item.filename);
    const idempKey = idemKeys[itemKey] ?? crypto.randomUUID();
    setIdemKeys((prev) => ({ ...prev, [itemKey]: idempKey }));
    setBusyKey(itemKey);
    setErrorMsg(null);
    setViolations([]);

    try {
      await registerManifest(
        { directory: item.directory, filename: item.filename, kind },
        idempKey,
      );
      setIdemKeys((prev) => {
        const next = { ...prev };
        delete next[itemKey];
        return next;
      });
      onRegistered();
    } catch (error: unknown) {
      if (error instanceof ApiError) {
        if (error.kind === "UNAUTHENTICATED") {
          onUnauthenticated();
          return;
        }
        setErrorMsg(error.message);
        setViolations(error.details.violations ?? []);
        if (error.kind === "MANIFEST_REJECTED") {
          setIdemKeys((prev) => {
            const next = { ...prev };
            delete next[itemKey];
            return next;
          });
        }
      } else {
        setErrorMsg("Gagal mendaftarkan manifest.");
      }
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <Card
      as="section"
      padding="compact"
      className="mb-4 min-w-0 [&_h2]:mt-0 [&_h2]:mb-2 [&_h3]:mt-4 [&_h3]:mb-2 [&_h3]:text-base"
      aria-labelledby="manifest-heading"
    >
      <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-2 [&>h2]:mb-0">
        <h2 id="manifest-heading">Manifest Lokal</h2>
        <p className="field-hint">
          Berkas dibaca langsung dari folder server yang diizinkan (tanpa unggah berkas).
        </p>
      </div>

      {errorMsg ? (
        <div className="state-view state-error benchmark-alert" role="alert">
          <p>{errorMsg}</p>
          {violations.length > 0 ? (
            <ul className="mt-2 mb-0 list-disc pl-5">
              {violations.map((v, i) => (
                <li key={`${v.code}-${i}`}>
                  <strong>{v.code}</strong>: {v.message}
                  {v.record_ids.length > 0 ? (
                    <span className="break-words">
                      {" "}
                      (ID: {v.record_ids.join(", ")}
                      {v.total > v.record_ids.length ? ` — total ${v.total}` : ""})
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      <h3>Berkas Tersedia</h3>
      {available.length === 0 ? (
        <p className="field-hint">Belum ada berkas .json di direktori manifest yang diizinkan.</p>
      ) : (
        <div className="table-wrap table-wrap-sticky">
          <table className="data-table benchmark-manifest-table">
            <caption className="visually-hidden">Daftar berkas manifest tersedia</caption>
            <thead>
              <tr>
                <th scope="col">Direktori</th>
                <th scope="col">Berkas</th>
                <th scope="col">Jenis</th>
                <th scope="col">Status</th>
                <th scope="col">Aksi</th>
              </tr>
            </thead>
            <tbody>
              {available.map((item) => {
                const key = `${item.directory}/${item.filename}`;
                const kind = kinds[key] ?? defaultKindFor(item.filename);
                const busy = busyKey === key;
                return (
                  <tr key={key}>
                    <td data-label="Direktori">{item.directory}</td>
                    <td data-label="Berkas" className="cell-primary">
                      <code className="md:whitespace-nowrap">{item.filename}</code>
                    </td>
                    <td data-label="Jenis">
                      <select
                        aria-label={`Jenis manifest ${item.filename}`}
                        value={kind}
                        disabled={busy}
                        onChange={(e) => {
                          setKinds((prev) => ({ ...prev, [key]: e.target.value as ManifestKind }));
                          setIdemKeys((prev) => {
                            const next = { ...prev };
                            delete next[key];
                            return next;
                          });
                        }}
                      >
                        <option value="PENGEMBANGAN">Pengembangan</option>
                        <option value="DAFTAR_ID_UJI">Daftar ID Uji</option>
                      </select>
                    </td>
                    <td data-label="Status">
                      {item.registered ? "Terdaftar" : "Belum terdaftar"}
                    </td>
                    <td data-label="Aksi">
                      <button
                        type="button"
                        className="button-secondary"
                        disabled={busy}
                        onClick={() => handleRegister(item)}
                      >
                        {busy ? "Mendaftarkan…" : item.registered ? "Daftarkan ulang" : "Daftarkan"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <h3>Manifest Terdaftar</h3>
      {registered.length === 0 ? (
        <p className="field-hint">Belum ada manifest yang terdaftar.</p>
      ) : (
        <div className="table-wrap table-wrap-sticky">
          <table className="data-table">
            <caption className="visually-hidden">Daftar manifest terdaftar</caption>
            <thead>
              <tr>
                <th scope="col">Berkas</th>
                <th scope="col">Jenis / Label</th>
                <th scope="col">Jumlah</th>
                <th scope="col">SHA-256</th>
                <th scope="col">Peringatan</th>
                <th scope="col">Didaftarkan</th>
              </tr>
            </thead>
            <tbody>
              {registered.map((m) => (
                <tr key={m.id}>
                  <td data-label="Berkas" className="cell-primary">
                    <code className="md:whitespace-nowrap">{m.filename}</code>
                    <span className="cell-sub">{m.directory_key}</span>
                  </td>
                  <td data-label="Jenis / Label">
                    {m.kind} · {m.dataset_label}
                    {m.kind === "DAFTAR_ID_UJI" ? (
                      <span className="cell-sub">{m.is_active ? "Aktif" : "Nonaktif"}</span>
                    ) : (
                      <span className="cell-sub">
                        {m.labels_available ? "Berlabel" : "Tanpa label"}
                      </span>
                    )}
                  </td>
                  <td data-label="Jumlah">{m.record_count}</td>
                  <td data-label="SHA-256">
                    <code className="md:whitespace-nowrap" title={m.sha256}>
                      {shortSha(m.sha256)}
                    </code>
                  </td>
                  <td data-label="Peringatan">
                    {m.warnings.length === 0
                      ? "—"
                      : m.warnings.map((w) => WARNING_LABELS[w] ?? w).join("; ")}
                  </td>
                  <td data-label="Didaftarkan">
                    {formatWib(m.registered_at)}
                    <span className="cell-sub">{m.registered_by.display_name}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
