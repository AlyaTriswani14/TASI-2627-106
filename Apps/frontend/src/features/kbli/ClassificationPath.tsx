// Panel "Struktur Klasifikasi" ala OSS (fitur 003 T060; FR-011, R6).
// Jalur kategori → … → entri dapat diklik, entri aktif ditandai "Anda di sini", dan turunan langsung
// dapat diklik. Kelompok (5 digit) tidak memiliki tingkat turunan.
import { Link } from "react-router";
import { levelLabel } from "./kbliFormat";
import type { KbliLevel, KbliNode } from "./types";

interface ClassificationPathProps {
  path: KbliNode[];
  childNodes: KbliNode[];
  level: KbliLevel;
}

export function ClassificationPath({ path, childNodes, level }: ClassificationPathProps) {
  return (
    <section className="card detail-section kbli-structure" aria-labelledby="kbli-structure-title">
      <h2 id="kbli-structure-title">Struktur Klasifikasi</h2>
      <ol className="m-0 list-none px-3.5 py-3">
        {path.map((node) => (
          <li
            key={node.code}
            className={`relative flex flex-col gap-0.5 border-l-[3px] py-1.5 pl-4 [overflow-wrap:anywhere] ${
              node.current ? "border-l-primary bg-brand-soft" : "border-l-line-soft"
            }`}
          >
            <span className="self-start rounded-full bg-primary-container px-2.5 py-0.5 text-xs font-semibold text-on-primary-container">
              {levelLabel(node.level)}
            </span>
            {node.current ? (
              <span className="py-2 font-semibold" aria-current="page">
                <span className="font-mono font-bold tabular-nums">{node.code}</span> {node.title}
                <span className="ml-2 inline-block rounded-full bg-primary px-2.5 py-0.5 text-xs font-semibold text-white">
                  Anda di sini
                </span>
              </span>
            ) : (
              <Link className="inline-block min-h-11 py-2 text-primary no-underline hover:text-brand hover:underline" to={`/referensi/kbli/${node.code}`}>
                <span className="font-mono font-bold tabular-nums">{node.code}</span> {node.title}
              </Link>
            )}
          </li>
        ))}
      </ol>
      <div className="border-t border-line-soft px-3.5 pb-3">
        {childNodes.length > 0 ? (
          <>
            <h3 className="mt-3 mb-1 text-[0.9375rem]">
              Turunan langsung: {levelLabel(childNodes[0].level)} ({childNodes.length})
            </h3>
            <ul className="kbli-children-list m-0 list-none p-0 [&>li]:border-b [&>li]:border-line-soft [&>li]:[overflow-wrap:anywhere] [&>li:last-child]:border-b-0 [&_a]:block [&_a]:min-h-11 [&_a]:py-2.5">
              {childNodes.map((child) => (
                <li key={child.code}>
                  <Link to={`/referensi/kbli/${child.code}`}>
                    <span className="font-mono font-bold">{child.code}</span> {child.title}
                  </Link>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="mt-3 mb-0 text-muted">
            {level === "KELOMPOK"
              ? "Kelompok (5 digit) adalah tingkat terendah; tidak ada tingkat turunan."
              : "Tidak ada tingkat turunan."}
          </p>
        )}
      </div>
    </section>
  );
}
