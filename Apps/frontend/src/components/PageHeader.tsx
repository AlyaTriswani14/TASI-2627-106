// Kepala halaman yang seragam tanpa kotak berlebih: breadcrumb tipis, judul, ikon/kode opsional, keterangan, dan aksi (KT-56, KT-191).
import type { ReactNode } from "react";
import { Link } from "react-router";

interface PageHeaderProps {
  title: string;
  back?: { to: string; label: string };
  leading?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, back, leading, description, actions }: PageHeaderProps) {
  return (
    <header className="page-header mb-5 flex flex-col gap-2 print:mb-3">
      {back ? (
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-[13px] font-medium text-muted print:hidden">
          <Link className="text-muted no-underline hover:text-primary hover:underline" to={back.to}>
            {back.label}
          </Link>
          <span aria-hidden="true" className="text-subtle">
            ›
          </span>
          <span className="truncate text-ink" aria-current="page">
            {title}
          </span>
        </nav>
      ) : null}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-3.5">
          {leading ? <div className="shrink-0">{leading}</div> : null}
          <div className="min-w-0 flex-1">
            <h1 className="font-headline text-[1.5rem] leading-[1.3] font-semibold tracking-[-0.02em] text-ink text-balance md:text-headline-lg">
              {title}
            </h1>
            {description ? (
              <div className="mt-1.5 text-sm text-muted text-pretty [&>p]:mt-1.5 [&>p]:mb-0">
                {description}
              </div>
            ) : null}
          </div>
        </div>
        {actions ? <div className="actions w-full md:w-auto print:hidden">{actions}</div> : null}
      </div>
    </header>
  );
}
