import Link from "next/link";
import type { ReactNode } from "react";
import { ThemeToggle } from "./ThemeToggle";

export const APP_NAME = "Agentic AI Social Media Manager";
export const CONTACT_EMAIL = "workwithlensepic@gmail.com";
export const EFFECTIVE_DATE = "December 19, 2026";

const linkClass =
  "text-success underline decoration-[color-mix(in_srgb,var(--success)_40%,transparent)] underline-offset-4 hover:text-success";

export function LegalLink({ href, children }: { href: string; children: ReactNode }) {
  const external = href.startsWith("http") || href.startsWith("mailto:");
  if (external) {
    return (
      <a href={href} className={`${linkClass} break-all`}>
        {children}
      </a>
    );
  }
  return (
    <Link href={href} className={linkClass}>
      {children}
    </Link>
  );
}

export function LegalSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold text-foreground sm:text-xl">{title}</h2>
      <div className="space-y-3 text-[15px] leading-7 text-foreground/75">{children}</div>
    </section>
  );
}

export function LegalList({ items }: { items: ReactNode[] }) {
  return (
    <ul className="list-disc space-y-2 pl-6 marker:text-success">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}

export function LegalSteps({ items }: { items: ReactNode[] }) {
  return (
    <ol className="list-decimal space-y-2 pl-6 marker:font-semibold marker:text-success">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ol>
  );
}

export function LegalPage({
  title,
  intro,
  children,
}: {
  title: string;
  intro: ReactNode;
  children: ReactNode;
}) {
  return (
    <>
      <a className="skip-link" href="#main-content">Skip to content</a>
    <main id="main-content" tabIndex={-1} className="bg-atmosphere min-h-screen px-4 py-10 text-foreground sm:px-6 sm:py-14">
      <div className="mx-auto w-full max-w-3xl min-w-0">
        <header className="mb-8 space-y-3">
          <p className="text-sm font-medium tracking-wide text-success">{APP_NAME}</p>
          <h1 className="text-3xl font-semibold leading-tight sm:text-4xl">{title}</h1>
          <p className="text-sm text-muted">Effective date: {EFFECTIVE_DATE}</p>
          <div className="text-[15px] leading-7 text-foreground/75">{intro}</div>
        </header>

        <article className="panel min-w-0 space-y-8 break-words p-5 sm:p-8">{children}</article>

        <footer className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-3 text-sm text-muted">
          <Link href="/privacy" className="inline-flex min-h-11 items-center hover:text-foreground">
            Privacy Policy
          </Link>
          <Link href="/terms" className="inline-flex min-h-11 items-center hover:text-foreground">
            Terms of Service
          </Link>
          <Link href="/data-deletion" className="inline-flex min-h-11 items-center hover:text-foreground">
            Data Deletion
          </Link>
          <Link href="/login" className="inline-flex min-h-11 items-center hover:text-foreground">
            Sign in
          </Link>
          <span className="ml-auto">
            <ThemeToggle compact />
          </span>
        </footer>
      </div>
    </main>
    </>
  );
}
