// Grid 22 kartu kategori KBLI 2025 A–V ala OSS (fitur 003 T058; R6, KT-131).
// Setiap kartu memakai batas `.card` (KT-58) dan menuju detail kategori.
import { Link } from "react-router";
import type { KbliCategory } from "./types";

export function CategoryCards({ items }: { items: KbliCategory[] }) {
  return (
    <ul
      className="m-0 grid list-none grid-cols-1 gap-3 p-0 min-[560px]:grid-cols-2 min-[900px]:grid-cols-3"
      aria-label="Kategori KBLI 2025"
    >
      {items.map((item) => (
        <li key={item.code}>
          <Link
            className="card group flex h-full min-h-11 items-start gap-3 px-4 py-3.5 text-ink no-underline transition-colors duration-150 hover:border-brand"
            to={`/referensi/kbli/${item.code}`}
          >
            <span className="inline-flex h-10 w-10 flex-none items-center justify-center rounded-[var(--radius-control)] bg-primary font-headline text-xl font-bold text-white">
              {item.code}
            </span>{" "}
            <span className="flex min-w-0 flex-col gap-1">
              <span className="font-semibold leading-[1.35] [overflow-wrap:anywhere] group-hover:text-brand group-hover:underline">
                {item.title}
              </span>{" "}
              <span className="text-xs font-medium text-muted">{item.major_group_count} golongan pokok</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
