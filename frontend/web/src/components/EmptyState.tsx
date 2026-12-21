import Link from "next/link";
import type { ReactNode } from "react";
import { HelpButton } from "./HelpTip";

/**
 * One consistent empty state for the whole panel (Phase 4, item 22):
 * icon + one clear line + a CTA where an action exists. Replaces the
 * old mix of bare one-line panels that looked broken rather than empty.
 *
 * `compact` drops the outer panel chrome for use inside an existing
 * card/table cell.
 */
const ICONS: Record<string, ReactNode> = {
  agent: <path d="M12 3v3m0 0a5 5 0 0 1 5 5v3a5 5 0 0 1-10 0v-3a5 5 0 0 1 5-5Zm-7 15c1.5-2.5 4-4 7-4s5.5 1.5 7 4" />,
  influencer: <path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 8c1.2-3.2 3.9-5 7-5s5.8 1.8 7 5" />,
  page: <path d="M5 4h11l3 3v13H5Zm11 0v3h3M8.5 12h7M8.5 16h5" />,
  comment: <path d="M4 5h16v11H9l-5 4Zm4 4h8M8 12h5" />,
  queue: <path d="M4 6h16M4 12h16M4 18h10" />,
  chart: <path d="M4 20V10m6 10V4m6 16v-8m4 8H2" />,
  activity: <path d="M3 12h4l3-7 4 14 3-7h4" />,
  bell: <path d="M6 16v-5a6 6 0 0 1 12 0v5l1.5 3h-15Zm4 5a2.2 2.2 0 0 0 4 0" />,
  check: <path d="m5 13 4 4L19 7" />,
  inbox: <path d="M3 13 6 5h12l3 8v6H3Zm0 0h6l1.5 2h3L15 13h6" />,
};

export function EmptyState({
  icon = "inbox",
  title,
  message,
  ctaHref,
  ctaLabel,
  ctaOnClick,
  compact = false,
  helpTopic,
}: {
  icon?: keyof typeof ICONS;
  title: string;
  message?: string;
  ctaHref?: string;
  ctaLabel?: string;
  /** Wave 56: in-place next action (clear a filter) instead of a link. */
  ctaOnClick?: () => void;
  compact?: boolean;
  /** Wave 23: Help Center topic id — adds a Get help button. */
  helpTopic?: string;
}) {
  return (
    <div
      className={
        compact
          ? "flex flex-col items-center gap-1.5 px-4 py-8 text-center"
          : // Wave 42: bg-surface token, not bg-white/[0.03] — the
            // hardcoded white tint vanished on the light theme and
            // glowed on dark; the token is parity-correct in both.
            "flex flex-col items-center gap-1.5 rounded-2xl border border-dashed border-stroke-2 bg-surface px-6 py-10 text-center"
      }
    >
      <span
        aria-hidden="true"
        className="mb-1 flex h-11 w-11 items-center justify-center rounded-full border border-stroke bg-inset text-success"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
          {ICONS[icon] ?? ICONS.inbox}
        </svg>
      </span>
      <p className="text-[15px] font-semibold tracking-tight text-foreground">{title}</p>
      {message ? <p className="max-w-md text-sm leading-relaxed text-muted">{message}</p> : null}
      {(ctaHref && ctaLabel) || (ctaOnClick && ctaLabel) || helpTopic ? (
        <span className="mt-3 flex flex-wrap justify-center gap-2">
          {ctaHref && ctaLabel ? (
            <Link href={ctaHref} className="action action-primary">
              {ctaLabel}
            </Link>
          ) : ctaOnClick && ctaLabel ? (
            <button type="button" className="action action-primary min-h-11" onClick={ctaOnClick}>
              {ctaLabel}
            </button>
          ) : null}
          {helpTopic ? <HelpButton topic={helpTopic} /> : null}
        </span>
      ) : null}
    </div>
  );
}
