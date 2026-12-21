import type { Metadata } from "next";
import Link from "next/link";
import { ThemeToggle } from "@/components/ThemeToggle";

export const metadata: Metadata = {
  title: "Page not found — Agentic AI Social Media Manager",
  description: "The page you are looking for does not exist or has moved.",
};

export default function NotFound() {
  return (
    <>
      <a className="skip-link" href="#main-content">Skip to content</a>
    <main id="main-content" tabIndex={-1} className="bg-atmosphere relative flex min-h-dvh flex-col items-center justify-center px-4 py-10 text-foreground sm:px-6">
      <div className="absolute right-4 top-4">
        <ThemeToggle compact />
      </div>

      <section
        aria-labelledby="not-found-title"
        className="panel w-full max-w-md min-w-0 text-center sm:p-8"
      >
        <p className="text-sm font-medium tracking-wide text-success">
          Agentic AI Social Media Manager
        </p>
        <p
          aria-hidden="true"
          className="mt-4 font-serif text-7xl font-semibold leading-none text-foreground sm:text-8xl"
        >
          404
        </p>
        <h1
          id="not-found-title"
          className="mt-4 text-2xl font-semibold leading-tight"
        >
          This page could not be found
        </h1>
        <p className="mx-auto mt-3 max-w-sm text-[15px] leading-7 text-muted">
          The link may be broken, or the page may have moved. Head back to your
          dashboard, or sign in again if your session has ended.
        </p>

        <nav
          aria-label="Page not found"
          className="mt-7 flex flex-col gap-3 sm:flex-row sm:justify-center"
        >
          <Link
            href="/dashboard"
            className="inline-flex min-h-11 w-full items-center justify-center rounded-xl border border-[var(--primary-border)] bg-[var(--primary-bg)] px-5 py-2.5 font-medium text-[var(--primary-text)] transition hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent-2)] sm:w-auto"
          >
            Go to dashboard
          </Link>
          <Link
            href="/login"
            className="inline-flex min-h-11 w-full items-center justify-center rounded-xl border border-stroke bg-surface px-5 py-2.5 font-medium text-foreground transition hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent-2)] sm:w-auto"
          >
            Go to login
          </Link>
        </nav>
      </section>

      <p className="mt-6 text-center text-sm text-muted">
        Still stuck? Check the address for typos, then try again.
      </p>
    </main>
    </>
  );
}
