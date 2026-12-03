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
    <header className="page-header card page-header-card">
      {back ? (
        <Link className="back-link" to={back.to}>
          <span aria-hidden="true">←</span> {back.label}
        </Link>
      ) : null}
      <div className="page-header-row">
        <h1>{title}</h1>
        {actions ? <div className="actions">{actions}</div> : null}
      </div>
      {description ? <div className="page-description">{description}</div> : null}
    </header>
  );
}
