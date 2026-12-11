// Penjelajah KBLI 2025 ala OSS (fitur 003 T059; FR-008, FR-009, FR-013; R5–R6).
// Kata kunci hanya disimpan di state komponen. Hanya kata kunci berbentuk kode yang ditulis ke URL
// (`?kode=`), agar teks bebas yang mungkin memuat data pribadi tidak masuk riwayat peramban.
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { PageHeader } from "../../components/PageHeader";
import { StateView } from "../../components/StateView";
import { ApiError } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { KBLI_PAGE_SIZE, fetchKbliCategories, searchKbli } from "./api";
import { CategoryCards } from "./CategoryCards";
import {
  KBLI_SOURCE_LABEL,
  LEVEL_FILTER_OPTIONS,
  MATCH_LABELS,
  PDF_STATUS_LABELS,
  codeFromQuery,
  levelLabel,
  normalizeQuery,
} from "./kbliFormat";
import type { KbliCategories, KbliLevelFilter, KbliSearchPage } from "./types";

type Load<T> = { status: "idle" } | { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

interface Criteria {
  q: string;
  level: KbliLevelFilter;
  page: number;
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

export function KbliExplorerPage() {
  const { onUnauthenticated } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCode = codeFromQuery(searchParams.get("kode") ?? "");
  const [input, setInput] = useState(initialCode ?? "");
  const [level, setLevel] = useState<KbliLevelFilter>("SEMUA");
  const [criteria, setCriteria] = useState<Criteria | null>(
    initialCode ? { q: initialCode, level: "SEMUA", page: 1 } : null,
  );
  const [categories, setCategories] = useState<Load<KbliCategories>>({ status: "loading" });
  const [results, setResults] = useState<Load<KbliSearchPage>>({ status: "idle" });

  const handleError = useCallback(
    (error: unknown, fallback: string): string | null => {
      if (error instanceof ApiError && error.kind === "UNAUTHENTICATED") {
        onUnauthenticated();
        return null;
      }
      return errorMessage(error, fallback);
    },
    [onUnauthenticated],
  );

  const loadCategories = useCallback(() => {
    setCategories({ status: "loading" });
    const controller = new AbortController();
    fetchKbliCategories(controller.signal)
      .then((data) => setCategories({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = handleError(error, "Gagal memuat kategori KBLI 2025.");
        if (message) setCategories({ status: "error", message });
      });
    return () => controller.abort();
  }, [handleError]);

  useEffect(loadCategories, [loadCategories]);

  const runSearch = useCallback(() => {
    if (!criteria) {
      setResults({ status: "idle" });
      return;
    }
    setResults({ status: "loading" });
    const controller = new AbortController();
    searchKbli(criteria, controller.signal)
      .then((data) => setResults({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = handleError(error, "Gagal memuat hasil pencarian.");
        if (message) setResults({ status: "error", message });
      });
    return () => controller.abort();
  }, [criteria, handleError]);

  useEffect(runSearch, [runSearch]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const q = normalizeQuery(input);
    const code = codeFromQuery(input);
    // FR-013: hanya kode yang boleh tampil di URL; teks bebas menghapus `?kode=` yang lama.
    setSearchParams(code ? { kode: code } : {}, { replace: true });
    setCriteria(q || level !== "SEMUA" ? { q, level, page: 1 } : null);
  }

  function reset() {
    setInput("");
    setLevel("SEMUA");
    setCriteria(null);
    setSearchParams({}, { replace: true });
  }

  const version = categories.status === "ready" ? categories.data.version : null;
  const totalPages =
    results.status === "ready" ? Math.max(1, Math.ceil(results.data.total / KBLI_PAGE_SIZE)) : 1;

  return (
    <section className="page">
      <PageHeader
        title="KBLI 2025"
        description={
          <>
            <p>
              Sumber: <strong>{KBLI_SOURCE_LABEL}</strong>
              {version ? (
                <>
                  {" "}
                  · <span className={`kbli-pdf-status is-${version.pdf_match_status.toLowerCase()}`}>
                    {PDF_STATUS_LABELS[version.pdf_match_status]}
                  </span>
                </>
              ) : null}
            </p>
            <p>Telusuri kategori atau cari kode, judul, dan uraian. Halaman ini tidak memuat data usaha.</p>
          </>
        }
      />

      <form className="toolbar card kbli-search" role="search" onSubmit={submit}>
        <label className="toolbar-item">
          <span>Cari kode, judul, atau uraian</span>
          <input
            type="search"
            value={input}
            maxLength={100}
            autoComplete="off"
            placeholder="Mis. 10794 atau keripik"
            onChange={(e) => setInput(e.target.value)}
          />
        </label>
        <label className="toolbar-item">
          <span>Tingkat</span>
          <select value={level} onChange={(e) => setLevel(e.target.value as KbliLevelFilter)}>
            {LEVEL_FILTER_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <div className="toolbar-actions">
          <button type="submit">Cari</button>
          <button type="button" className="button-secondary" onClick={reset}>
            Hapus pencarian
          </button>
        </div>
      </form>

      {criteria ? (
        <SearchResults
          results={results}
          page={criteria.page}
          totalPages={totalPages}
          onRetry={runSearch}
          onPage={(page) => setCriteria({ ...criteria, page })}
        />
      ) : (
        <>
          {categories.status === "loading" ? <StateView state="loading" message="Memuat kategori KBLI 2025…" /> : null}
          {categories.status === "error" ? (
            <StateView state="error" message={categories.message} onRetry={loadCategories} />
          ) : null}
          {categories.status === "ready" ? <CategoryCards items={categories.data.items} /> : null}
        </>
      )}
    </section>
  );
}

interface SearchResultsProps {
  results: Load<KbliSearchPage>;
  page: number;
  totalPages: number;
  onRetry: () => void;
  onPage: (page: number) => void;
}

function SearchResults({ results, page, totalPages, onRetry, onPage }: SearchResultsProps) {
  if (results.status === "loading" || results.status === "idle") {
    return <StateView state="loading" message="Mencari di KBLI 2025…" />;
  }
  if (results.status === "error") return <StateView state="error" message={results.message} onRetry={onRetry} />;
  const { data } = results;
  if (data.items.length === 0) {
    return (
      <div className="state-view state-empty kbli-empty" role="status">
        <p>Tidak ada entri KBLI 2025 yang cocok.</p>
        <ul>
          <li>Periksa ejaan atau gunakan kata yang lebih umum, mis. "keripik" alih-alih "keripik pisang".</li>
          <li>Pilih "Semua tingkat" pada filter tingkat.</li>
          <li>Cari dengan kode 1–5 digit atau huruf kategori A–V.</li>
        </ul>
      </div>
    );
  }
  return (
    <>
      <p className="result-count" role="status">
        {data.total.toLocaleString("id-ID")} hasil
      </p>
      <ul className="kbli-results" aria-label="Hasil pencarian KBLI 2025">
        {data.items.map((item) => (
          <li key={item.code} className="card kbli-result">
            <div className="kbli-result-head">
              <span className="kbli-level">{levelLabel(item.level)}</span>
              {item.match ? <span className="kbli-match">{MATCH_LABELS[item.match]}</span> : null}
            </div>
            <Link className="kbli-result-title" to={`/referensi/kbli/${item.code}`}>
              <span className="kbli-code">{item.code}</span> {item.title}
            </Link>
            {item.snippet && item.snippet.trim() !== item.title.trim() ? (
              <p className="kbli-snippet">{item.snippet}</p>
            ) : null}
          </li>
        ))}
      </ul>
      {totalPages > 1 ? (
        <nav className="pagination card" aria-label="Halaman hasil KBLI 2025">
          <button type="button" className="button-secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>
            Sebelumnya
          </button>
          <span>
            Halaman {page} dari {totalPages}
          </span>
          <button
            type="button"
            className="button-secondary"
            disabled={page >= totalPages}
            onClick={() => onPage(page + 1)}
          >
            Berikutnya
          </button>
        </nav>
      ) : null}
    </>
  );
}
