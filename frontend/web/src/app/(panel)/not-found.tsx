import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Page not found · Agentic Panel",
};

/**
 * Wave 117: notFound() inside a panel route (e.g. a malformed job id)
 * rendered the ROOT not-found inside the panel layout — a second
 * <main id="main-content"> and a second skip link nested in the
 * panel's own main. This panel-scoped version keeps the layout's
 * single main/skip link and just offers the way back.
 */
export default function PanelNotFound() {
  return (
    <section
      aria-labelledby="panel-not-found-title"
      className="panel mx-auto w-full max-w-md min-w-0 text-center sm:p-8"
    >
      <p aria-hidden="true" className="font-serif text-7xl font-semibold leading-none text-foreground sm:text-8xl">
        404
      </p>
      <h1 id="panel-not-found-title" className="mt-4 text-2xl font-semibold leading-tight">
        This page could not be found
      </h1>
      <p className="mx-auto mt-3 max-w-sm text-[15px] leading-7 text-muted">
        The link may be broken, or the page may have moved.
      </p>
      <nav aria-label="Page not found" className="mt-7 flex flex-col gap-3 sm:flex-row sm:justify-center">
        <Link
          href="/dashboard"
          className="inline-flex min-h-11 w-full items-center justify-center rounded-xl border border-[var(--primary-border)] bg-[var(--primary-bg)] px-5 py-2.5 font-medium text-[var(--primary-text)] transition hover:brightness-110 sm:w-auto"
        >
          Go to dashboard
        </Link>
        <Link
          href="/activity"
          className="inline-flex min-h-11 w-full items-center justify-center rounded-xl border border-stroke bg-surface px-5 py-2.5 font-medium text-foreground transition hover:bg-surface-2 sm:w-auto"
        >
          Go to activity
        </Link>
      </nav>
    </section>
  );
}
