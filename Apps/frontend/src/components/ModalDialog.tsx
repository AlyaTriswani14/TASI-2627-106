import { useEffect, useRef, type ReactNode, type RefObject } from "react";
import { FOCUSABLE_SELECTOR, resolveTabWrapIndex, shouldDismissOnEscape } from "./modalFocus";

export interface ModalDialogProps {
  labelledBy: string;
  onClose?: () => void;
  closeDisabled?: boolean;
  initialFocusRef?: RefObject<HTMLElement | null>;
  maxWidthClass?: string;
  padding?: "none" | "normal";
  zIndexClass?: string;
  className?: string;
  children: ReactNode;
}

function getVisibleFocusables(container: HTMLElement | null): HTMLElement[] {
  if (!container) return [];
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (el) => el.getClientRects().length > 0,
  );
}

/**
 * Dialog modal terakses dengan focus trap, Escape, klik backdrop, dan pemulihan fokus pemicu.
 */
export function ModalDialog({
  labelledBy,
  onClose,
  closeDisabled = false,
  initialFocusRef,
  maxWidthClass = "max-w-[520px]",
  padding = "normal",
  zIndexClass = "z-[110]",
  className = "",
  children,
}: ModalDialogProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  const closeDisabledRef = useRef(closeDisabled);

  onCloseRef.current = onClose;
  closeDisabledRef.current = closeDisabled;

  // Efek mount/unmount tunggal agar perubahan state anak tidak me-reset fokus pengguna.
  useEffect(() => {
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;

    if (initialFocusRef?.current) {
      initialFocusRef.current.focus();
    } else {
      const focusables = getVisibleFocusables(dialogRef.current);
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        dialogRef.current?.focus();
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        if (shouldDismissOnEscape(Boolean(onCloseRef.current), Boolean(closeDisabledRef.current))) {
          event.preventDefault();
          event.stopPropagation();
          onCloseRef.current?.();
        }
        return;
      }

      if (event.key !== "Tab") return;

      const focusables = getVisibleFocusables(dialogRef.current);
      if (focusables.length === 0) {
        event.preventDefault();
        dialogRef.current?.focus();
        return;
      }

      const activeElement = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      const activeIndex = activeElement ? focusables.indexOf(activeElement) : -1;
      const nextIndex = resolveTabWrapIndex(focusables.length, activeIndex, event.shiftKey);
      if (nextIndex !== null) {
        event.preventDefault();
        focusables[nextIndex]?.focus();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      if (previousFocusRef.current?.isConnected) {
        previousFocusRef.current.focus();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const dialogClasses = [
    "card max-h-[90vh] w-full overflow-y-auto bg-surface border border-line rounded-[var(--radius-card)] text-left shadow-xl transition duration-200 ease-civic starting:opacity-0 starting:scale-95",
    maxWidthClass,
    padding === "normal" ? "p-5" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div
      className={`fixed inset-0 ${zIndexClass} grid place-items-center bg-slate-900/55 p-4 transition-opacity duration-150 starting:opacity-0`}
      onMouseDown={(event) => {
        if (
          event.target === event.currentTarget &&
          shouldDismissOnEscape(Boolean(onClose), Boolean(closeDisabled))
        ) {
          onClose?.();
        }
      }}
    >
      <div
        ref={dialogRef}
        className={dialogClasses}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
      >
        {children}
      </div>
    </div>
  );
}
