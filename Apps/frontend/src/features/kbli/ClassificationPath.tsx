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
      <ol className="kbli-path">
        {path.map((node) => (
          <li key={node.code} className={node.current ? "kbli-path-item is-current" : "kbli-path-item"}>
            <span className="kbli-level">{levelLabel(node.level)}</span>
            {node.current ? (
              <span className="kbli-path-current" aria-current="page">
                <span className="kbli-code">{node.code}</span> {node.title}
                <span className="kbli-here">Anda di sini</span>
              </span>
            ) : (
              <Link to={`/referensi/kbli/${node.code}`}>
                <span className="kbli-code">{node.code}</span> {node.title}
              </Link>
            )}
          </li>
        ))}
      </ol>
      <div className="kbli-children">
        {childNodes.length > 0 ? (
          <>
            <h3>
              Turunan langsung: {levelLabel(childNodes[0].level)} ({childNodes.length})
            </h3>
            <ul className="kbli-children-list">
              {childNodes.map((child) => (
                <li key={child.code}>
                  <Link to={`/referensi/kbli/${child.code}`}>
                    <span className="kbli-code">{child.code}</span> {child.title}
                  </Link>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="muted">
            {level === "KELOMPOK"
              ? "Kelompok (5 digit) adalah tingkat terendah; tidak ada tingkat turunan."
              : "Tidak ada tingkat turunan."}
          </p>
        )}
      </div>
    </section>
  );
}
