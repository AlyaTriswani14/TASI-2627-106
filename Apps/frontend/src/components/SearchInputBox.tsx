import { useRef } from "react";
import { searchInputPaddingClass } from "./searchInputState";

export interface SearchInputBoxProps {
  id: string;
  name?: string;
  label: string;
  value: string;
  placeholder?: string;
  maxLength?: number;
  isSearching?: boolean;
  wrapperClassName?: string;
  onChange: (value: string) => void;
  onClear: () => void;
}

/**
 * Input pencarian live dengan indikator proses halus ("Mencari…") dan tombol bersihkan cepat ≥ 44 px.
 */
export function SearchInputBox({
  id,
  name,
  label,
  value,
  placeholder,
  maxLength,
  isSearching = false,
  wrapperClassName,
  onChange,
  onClear,
}: SearchInputBoxProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const hasValue = value.length > 0;

  return (
    <div className={["toolbar-item", wrapperClassName].filter(Boolean).join(" ")}>
      <label htmlFor={id}>{label}</label>
      <div className="relative w-full">
        <input
          ref={inputRef}
          id={id}
          name={name}
          type="search"
          autoComplete="off"
          placeholder={placeholder}
          maxLength={maxLength}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={[
            "w-full [&::-webkit-search-cancel-button]:hidden",
            searchInputPaddingClass(hasValue, isSearching),
          ]
            .filter(Boolean)
            .join(" ")}
        />
        {isSearching ? (
          <span
            aria-hidden="true"
            className={`pointer-events-none absolute inset-y-0 ${
              hasValue ? "right-11" : "right-3"
            } inline-flex items-center gap-1.5 text-xs font-medium text-muted`}
          >
            <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-brand border-t-transparent" />
            <span>Mencari…</span>
          </span>
        ) : null}
        {hasValue ? (
          <button
            type="button"
            aria-label="Bersihkan kata kunci"
            className="absolute inset-y-0 right-0 inline-flex min-h-11 w-11 items-center justify-center rounded-r-[var(--radius-control)] border-0 bg-transparent p-0 text-lg leading-none text-muted hover:bg-slate-100 hover:text-ink"
            onClick={() => {
              onClear();
              inputRef.current?.focus();
            }}
          >
            ×
          </button>
        ) : null}
      </div>
    </div>
  );
}
