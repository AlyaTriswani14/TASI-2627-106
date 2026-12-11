// Grid 22 kartu kategori KBLI 2025 A–V ala OSS (fitur 003 T058; R6, KT-131).
// Setiap kartu memakai batas `.card` (KT-58) dan menuju detail kategori.
import { Link } from "react-router";
import type { KbliCategory } from "./types";

export function CategoryCards({ items }: { items: KbliCategory[] }) {
  return (
    <ul className="kbli-category-grid" aria-label="Kategori KBLI 2025">
      {items.map((item) => (
        <li key={item.code}>
          <Link
            className="card kbli-category-card"
            to={`/referensi/kbli/${item.code}`}
            aria-label={`Kategori ${item.code}: ${item.title}, ${item.major_group_count} golongan pokok`}
          >
            <span className="kbli-category-letter" aria-hidden="true">
              {item.code}
            </span>
            <span className="kbli-category-body">
              <span className="kbli-category-title">{item.title}</span>
              <span className="kbli-category-count">{item.major_group_count} golongan pokok</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
