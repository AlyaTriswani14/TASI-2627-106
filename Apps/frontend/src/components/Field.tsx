// Isian berlabel dengan pesan kesalahan tepat di dekat isian (FR-016).
import type { ReactNode } from "react";

interface FieldProps {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  required?: boolean;
  children: ReactNode;
}

export function Field({ id, label, error, hint, required, children }: FieldProps) {
  return (
    <div className={`field flex flex-col gap-1.5 mb-4 scroll-mt-20${error ? " field-invalid" : ""}`}>
      <label className="font-semibold" htmlFor={id}>
        {label}
        {required ? <span className="font-normal text-muted"> (wajib)</span> : null}
      </label>
      {children}
      {hint && !error ? <p className="field-hint m-0 text-sm text-muted">{hint}</p> : null}
      {error ? (
        <p className="field-error m-0 text-sm font-semibold text-danger" id={`${id}-error`} role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}
