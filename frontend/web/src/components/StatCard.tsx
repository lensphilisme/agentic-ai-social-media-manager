"use client";

import { t } from "@/lib/i18n";
import { useLocale } from "./useLocale";

/**
 * Wave 42: dropped the diagonal colour-gradient wash (emerald/rose/
 * amber at 15% — the generic AI-dashboard tell, and tuned for dark
 * only). The accent is now a 2px rule in the semantic token, the label
 * uses the shared eyebrow style, and the value is tabular so digits
 * do not jitter as counts update.
 */
export function StatCard(props: {
  label: string;
  value: string | number;
  note?: string;
  accent?: "amber" | "mint" | "rose";
  /** Wave 53: when set the whole card is one link to where the number
   *  is acted on (approvals -> Studio), instead of a dead-end stat the
   *  user reads then hunts the sidebar for. */
  href?: string;
}) {
  const [locale] = useLocale();
  const rule =
    props.accent === "mint"
      ? "bg-[var(--accent-2)]"
      : props.accent === "rose"
        ? "bg-[var(--danger)]"
        : "bg-[var(--accent)]";

  const body = (
    <>
      <div aria-hidden="true" className={`absolute inset-x-0 top-0 h-0.5 ${rule}`} />
      <div className="ds-eyebrow">{props.label}</div>
      <div className="ds-stat-value mt-2.5 text-3xl font-semibold">{props.value}</div>
      {props.note ? <div className="ds-meta mt-1.5">{props.note}</div> : null}
      {props.href ? <div aria-hidden="true" className="ds-meta mt-2 font-medium text-foreground/70">{t(locale, "openCard")}</div> : null}
    </>
  );
  const className = "relative block overflow-hidden rounded-2xl border border-stroke bg-surface p-5 shadow-[var(--card-shadow)]";
  if (props.href) {
    return (
      <a href={props.href} aria-label={t(locale, "openCardAria", { label: props.label, value: String(props.value) })}
        className={`${className} transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2`}>
        {body}
      </a>
    );
  }
  return (
    <div className={className}>{body}</div>
  );
}
