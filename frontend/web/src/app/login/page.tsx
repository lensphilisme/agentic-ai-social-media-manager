"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiPostJson, clearSessionCache } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LanguageToggle } from "@/components/LanguageToggle";
import { useLocale } from "@/components/useLocale";
import { t } from "@/lib/i18n";

export default function LoginPage() {
  const [locale] = useLocale();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorRef = useRef<HTMLParagraphElement>(null);
  // Failed sign-in: role="alert" announces, and focus moves to the
  // error so keyboard/screen-reader users land on it instead of
  // staying in the password field with no pointer to what failed.
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true); setError(null);
    try {
      await apiPostJson("/auth/login", { email: data.get("email"), password: data.get("password"), code: data.get("code") || "" });
      clearSessionCache();
      // Wave 75: honour an internal ?next= so a deep link that bounced
      // to sign-in resumes where the user was headed. Same-origin
      // paths only — never an open redirect.
      const next = new URLSearchParams(window.location.search).get("next") || "";
      // Wave 76: also reject the backslash spelling (/\host), which
      // some URL parsers normalise to protocol-relative //host.
      const dest = /^\/(?![/\\])[^\s\\]*$/.test(next) && !next.startsWith("/login") ? next : "/dashboard";
      router.replace(dest); router.refresh();
    } catch {
      setError(t(locale, "signInFailed"));
    } finally { setBusy(false); }
  }

  return <><a className="skip-link" href="#main-content">{t(locale, "skipToSignIn")}</a><main id="main-content" tabIndex={-1} className="relative flex min-h-screen flex-col items-center justify-center gap-5 bg-atmosphere px-5 py-8 text-foreground">
    <div className="absolute right-4 top-4 flex max-w-[calc(100vw-2rem)] flex-nowrap items-center justify-end gap-2"><LanguageToggle compact /><ThemeToggle compact /></div>
    <form method="post" onSubmit={submit} aria-busy={busy} aria-describedby={error ? "login-error" : undefined} className="w-full max-w-sm space-y-5 rounded-2xl border border-stroke bg-surface p-7">
      <h1 className="text-2xl font-semibold">{t(locale, "signIn")}</h1>
      <label className="block text-sm" htmlFor="login-email">{t(locale, "email")}<input id="login-email" name="email" type="email" autoComplete="username" required aria-describedby={error ? "login-error" : undefined} className="mt-2 w-full rounded-lg bg-inset-2 p-3" /></label>
      <label className="block text-sm" htmlFor="login-password">{t(locale, "password")}<input id="login-password" name="password" type="password" autoComplete="current-password" required aria-describedby={error ? "login-error" : undefined} className="mt-2 w-full rounded-lg bg-inset-2 p-3" /></label>
      <label className="block text-sm" htmlFor="login-code">{t(locale, "authCode")}<input id="login-code" name="code" type="text" autoComplete="one-time-code" maxLength={64} aria-describedby={error ? "login-error" : undefined} className="mt-2 w-full rounded-lg bg-inset-2 p-3" /></label>
      {error && <p ref={errorRef} id="login-error" role="alert" tabIndex={-1} className="text-sm text-danger">{error}</p>}
      <button disabled={busy} className="action-solid w-full disabled:opacity-50">{busy ? t(locale, "signingIn") : t(locale, "signIn")}</button>
      <p className="text-center text-xs leading-5 text-muted">{t(locale, "loginHelp")}</p>
    </form>
    <nav aria-label={t(locale, "legalNav")} className="flex flex-wrap justify-center gap-x-5 gap-y-1 text-xs text-muted">
      <Link href="/privacy" className="inline-flex min-h-11 items-center hover:text-foreground">{t(locale, "privacyPolicy")}</Link>
      <Link href="/terms" className="inline-flex min-h-11 items-center hover:text-foreground">{t(locale, "termsOfService")}</Link>
      <Link href="/data-deletion" className="inline-flex min-h-11 items-center hover:text-foreground">{t(locale, "dataDeletion")}</Link>
    </nav>
  </main></>;
}
