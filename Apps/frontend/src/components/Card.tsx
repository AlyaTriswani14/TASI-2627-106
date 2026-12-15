import type { HTMLAttributes, ReactNode, Ref } from "react";

export type CardPadding = "none" | "compact" | "normal";

export interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: "div" | "section" | "article";
  padding?: CardPadding;
  className?: string;
  children?: ReactNode;
  ref?: Ref<HTMLDivElement>;
}

const PADDING_CLASS: Record<CardPadding, string> = {
  none: "",
  compact: "p-4",
  normal: "px-5 py-4",
};

/**
 * Kontainer kartu standar bertema sistem informasi dinas dengan padding terukur.
 */
export function Card({
  as: Component = "div",
  padding = "normal",
  className = "",
  children,
  ref,
  ...rest
}: CardProps) {
  const classes = [
    "card bg-surface border border-line-soft rounded-[var(--radius-card)] shadow-[var(--shadow-card)]",
    PADDING_CLASS[padding],
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <Component ref={ref as Ref<never>} className={classes} {...rest}>
      {children}
    </Component>
  );
}
