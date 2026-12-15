// Kepala halaman yang seragam: tautan kembali, judul, keterangan, dan tombol aksi (KT-56).
import type { ReactNode } from "react";
import { Link } from "react-router";

interface PageHeaderProps {
  title: string;
  back?: { to: string; label: string };
  description?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, back, description, actions }: PageHeaderProps) {
  return (
    <header className="page-header card mb-4 border-line-soft bg-surface px-5 py-4 print:border-0 print:px-0 print:shadow-none">
      {back ? (
        <Link
          className="mb-1 inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted no-underline hover:text-primary hover:underline print:hidden"
          to={back.to}
        >
          <span aria-hidden="true">←</span> {back.label}
        </Link>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-headline text-[1.5rem] leading-[1.3] font-semibold tracking-[-0.02em] text-ink md:text-[1.75rem]">
          {title}
        </h1>
        {actions ? <div className="actions w-full md:w-auto print:hidden">{actions}</div> : null}
      </div>
      {description ? <div className="mt-1.5 text-sm text-muted [&>p]:mt-1.5 [&>p]:mb-0">{description}</div> : null}
    </header>
  );
}
