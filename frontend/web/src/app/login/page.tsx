"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiPostJson, clearSessionCache } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function LoginPage() {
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
      router.replace("/dashboard"); router.refresh();
    } catch {
      setError("Sign-in failed. Check your credentials and authenticator code, or try again shortly.");
    } finally { setBusy(false); }
  }

  return <main className="relative flex min-h-screen flex-col items-center justify-center gap-5 bg-atmosphere px-5 py-8 text-foreground">
    <div className="absolute right-4 top-4"><ThemeToggle compact /></div>
    <form method="post" onSubmit={submit} aria-busy={busy} aria-describedby={error ? "login-error" : undefined} className="w-full max-w-sm space-y-5 rounded-2xl border border-stroke bg-surface p-7">
      <h1 className="text-2xl font-semibold">Sign in</h1>
      <label className="block text-sm" htmlFor="login-email">Email<input id="login-email" name="email" type="email" autoComplete="username" required aria-describedby={error ? "login-error" : undefined} className="mt-2 w-full rounded-lg bg-inset-2 p-3" /></label>
      <label className="block text-sm" htmlFor="login-password">Password<input id="login-password" name="password" type="password" autoComplete="current-password" required aria-describedby={error ? "login-error" : undefined} className="mt-2 w-full rounded-lg bg-inset-2 p-3" /></label>
      <label className="block text-sm" htmlFor="login-code">Authenticator or recovery code (if enabled)<input id="login-code" name="code" type="text" autoComplete="one-time-code" maxLength={64} aria-describedby={error ? "login-error" : undefined} className="mt-2 w-full rounded-lg bg-inset-2 p-3" /></label>
      {error && <p ref={errorRef} id="login-error" role="alert" tabIndex={-1} className="text-sm text-danger">{error}</p>}
      <button disabled={busy} className="w-full rounded-lg bg-emerald-400 p-3 font-medium text-slate-950 disabled:opacity-50">{busy ? "Signing in…" : "Sign in"}</button>
      <p className="text-center text-xs leading-5 text-muted">Accounts are created by your workspace admin — there is no public sign-up. New here? Ask your admin for your sign-in details or an invite link. Forgot your password? Your admin can reset it.</p>
    </form>
    <nav aria-label="Legal" className="flex flex-wrap justify-center gap-x-5 gap-y-1 text-xs text-muted">
      <Link href="/privacy" className="inline-flex min-h-11 items-center hover:text-foreground">Privacy Policy</Link>
      <Link href="/terms" className="inline-flex min-h-11 items-center hover:text-foreground">Terms of Service</Link>
      <Link href="/data-deletion" className="inline-flex min-h-11 items-center hover:text-foreground">Data Deletion</Link>
    </nav>
  </main>;
}
