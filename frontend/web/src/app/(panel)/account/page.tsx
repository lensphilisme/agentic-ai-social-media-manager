"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { SectionTabs } from "@/components/SectionTabs";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LanguageToggle } from "@/components/LanguageToggle";
import dynamic from "next/dynamic";
import { ListSkeleton } from "@/components/Skeleton";

// Wave 21: these panels live behind tabs; their code (and their
// mount fetches) load only when the tab is first opened.
const PanelLoading = () => <ListSkeleton label="Loading panel…" rows={2} />;
const AiSettingsPanel = dynamic(
  () => import("@/components/AiSettingsPanel").then((m) => m.AiSettingsPanel),
  { loading: PanelLoading },
);
const BackupPanel = dynamic(
  () => import("@/components/BackupPanel").then((m) => m.BackupPanel),
  { loading: PanelLoading },
);
const ApiKeysPanel = dynamic(
  () => import("@/components/ApiKeysPanel").then((m) => m.ApiKeysPanel),
  { loading: PanelLoading },
);
import { apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson, clearSessionCache } from "@/lib/api";
import { copyText, passwordStrength, relativeExpiry, searchSettings, securityEventLabel, type SettingsEntry } from "@/lib/account-ux";
import { bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";

type Settings = {
  timezone: string; daily_text_limit: number; daily_image_limit: number;
  daily_text_used: number; daily_image_used: number; totp_enabled: boolean; is_admin?: boolean;
};
type Session = { id: string; label: string; created_at: string; expires_at: string; current: boolean };
type SecurityEvent = { id: number; event_type: string; created_at: string };

const input = "mt-2 min-h-11 w-full rounded-lg border border-stroke-2 bg-inset-2 px-3";
const action = "action-solid disabled:opacity-50";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 disabled:opacity-50";
const card = "min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6";

async function loadAccount() {
  const [rawSettings, rawSessions, rawEvents] = await Promise.all([
    apiGetJson<unknown>("/account"),
    apiGetJson<unknown>("/account/sessions"),
    apiGetJson<unknown>("/account/security-events"),
  ]);
  // Wave 69: whole payload wrong = honest error + Retry; bad
  // session/event rows drop + count, good rows render.
  if (!isRec(rawSettings)
    || !isRec(rawSessions) || !Array.isArray(rawSessions.items)
    || !isRec(rawEvents) || !Array.isArray(rawEvents.items)) {
    throw new Error("Account settings could not be loaded — the server sent an incomplete answer. Try again in a moment.");
  }
  const settings: Settings = {
    timezone: str(rawSettings.timezone, "America/New_York", 64),
    daily_text_limit: num(rawSettings.daily_text_limit),
    daily_image_limit: num(rawSettings.daily_image_limit),
    daily_text_used: num(rawSettings.daily_text_used),
    daily_image_used: num(rawSettings.daily_image_used),
    totp_enabled: bool(rawSettings.totp_enabled),
    is_admin: bool(rawSettings.is_admin),
  };
  const sessions = cleanRows(rawSessions.items, (row) => {
    const id = typeof row.id === "string" || typeof row.id === "number"
      ? String(row.id) : "";
    if (!id) return null;
    return {
      id, label: str(row.label, "Unknown device", 500),
      created_at: str(row.created_at, "", 100),
      expires_at: str(row.expires_at, "", 100),
      current: bool(row.current),
    } satisfies Session;
  }, (row) => row.id);
  const events = cleanRows(rawEvents.items, (row) => {
    const id = idNum(row.id);
    return id === null ? null : {
      id, event_type: str(row.event_type, "event", 100),
      created_at: str(row.created_at, "", 100),
    } satisfies SecurityEvent;
  }, (row) => row.id);
  return {
    settings, sessions: sessions.rows, events: events.rows,
    dropped: sessions.dropped + events.dropped,
  };
}

function displayError(error: unknown) {
  // Api helpers throw plain language; show it instead of a generic line.
  if (error instanceof Error && error.message.trim()) return error.message;
  return "That could not be completed. Check your inputs and try again.";
}

function dateLabel(value: string, timeZone: string) {
  // Backend timestamps may arrive naive ("2026-12-12 10:00:00") — normalise
  // to ISO UTC, and never surface "Invalid Date" to the user.
  const iso = value.trim().replace(" ", "T");
  const absolute = /(?:Z|[+-]\d\d:?\d\d)$/i.test(iso) ? iso : `${iso}Z`;
  const date = new Date(absolute);
  if (Number.isNaN(date.getTime())) return "date unavailable";
  try {
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone }).format(date);
  } catch {
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
  }
}

/** Session labels are stored as raw user-agent strings; show a friendly
 *  "Chrome on Windows" instead of the full UA. */
function friendlyDevice(label: string) {
  const ua = label || "";
  // Logins proxied through the frontend arrive with a "node" user-agent.
  if (/^(node|undici|axios|python-requests)/i.test(ua)) return "Web session";
  if (!ua || !/mozilla|applewebkit|gecko/i.test(ua)) return ua || "Unknown device";
  const browser = /edg\//i.test(ua) ? "Edge"
    : /opr\/|opera/i.test(ua) ? "Opera"
    : /firefox\//i.test(ua) ? "Firefox"
    : /chrome\/|crios\//i.test(ua) ? "Chrome"
    : /safari\//i.test(ua) ? "Safari"
    : "Browser";
  const os = /iphone/i.test(ua) ? "iPhone"
    : /ipad/i.test(ua) ? "iPad"
    : /android/i.test(ua) ? "Android"
    : /windows/i.test(ua) ? "Windows"
    : /macintosh|mac os/i.test(ua) ? "Mac"
    : /linux/i.test(ua) ? "Linux"
    : "";
  return os ? `${browser} on ${os}` : browser;
}

const SESSIONS_PER_PAGE = 20;

function SessionRow({ session, timeZone, busy, onRevoke }: { session: Session; timeZone: string; busy: boolean; onRevoke: (id: string) => void }) {
  return <li className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
    <div className="min-w-0"><p className="break-words text-sm font-medium">{session.current ? "This device" : friendlyDevice(session.label)}</p><p className="text-sm text-muted">{session.current ? `${friendlyDevice(session.label)} · ` : ""}Signed in {dateLabel(session.created_at, timeZone)} · {relativeExpiry(session.expires_at)} ({dateLabel(session.expires_at, timeZone)})</p></div>
    {!session.current && <button className={secondary} disabled={busy} onClick={() => onRevoke(session.id)}>Revoke session</button>}
  </li>;
}


/** Wave 13B settings finder, completed wave 31: multi-term search
 *  ("AI key", "sign out", "team role") over every account-adjacent
 *  setting — including webhooks/team/legal, which live on other
 *  pages and were previously unfindable from here. */
function SettingsFinder() {
  const [query, setQuery] = useState("");
  const matches = searchSettings(query);
  function jump(entry: SettingsEntry) {
    setQuery("");
    if (entry.href) { window.location.href = entry.href; return; }
    const url = new URL(window.location.href);
    url.searchParams.set("tab", entry.tab ?? "profile");
    window.history.pushState(null, "", url);
    // SectionTabs listens for popstate to sync the visible tab.
    window.dispatchEvent(new PopStateEvent("popstate"));
    // Tab ids are uid-prefixed (Wave 40); focus the now-selected tab
    // after SectionTabs has synced from the URL.
    window.requestAnimationFrame(() => {
      document.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')?.focus();
    });
  }
  return (
    <div className="space-y-2">
      <label className="sr-only" htmlFor="settings-finder">Find a setting</label>
      <input
        id="settings-finder"
        className="field min-h-11 w-full"
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && matches.length) { e.preventDefault(); jump(matches[0]); }
          if (e.key === "Escape") setQuery("");
        }}
        placeholder="Find a setting — try “password”, “AI key”, “team”, “webhook”, “backup”…"
        aria-describedby="settings-finder-hint"
      />
      <p id="settings-finder-hint" className="sr-only">Type to filter settings, Enter jumps to the first match.</p>
      {query.trim() ? (
        matches.length ? (
          <>
          <p className="text-sm text-muted" role="status">{matches.length} matching setting{matches.length === 1 ? "" : "s"} — Enter opens the first.</p>
          <ul className="flex flex-wrap gap-2" aria-label="Matching settings">
            {matches.map((entry) => (
              <li key={entry.label}>
                <button type="button" className="action min-h-11" onClick={() => jump(entry)}>
                  {entry.label} <span className="text-muted">· {entry.where}</span>
                </button>
              </li>
            ))}
          </ul>
          </>
        ) : (
          <p className="text-sm text-muted" role="status">
            No setting matches “{query}”. Try “password”, “key”, “team”, “webhook” or “backup”.
          </p>
        )
      ) : null}
    </div>
  );
}

export default function AccountPage() {
  const [data, setData] = useState<Awaited<ReturnType<typeof loadAccount>> | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const [recovery, setRecovery] = useState<string[]>([]);
  const [sessionPage, setSessionPage] = useState(0);
  const [confirmRevokeOthers, setConfirmRevokeOthers] = useState(false);
  const [newPassword, setNewPassword] = useState("");
  const [copied, setCopied] = useState("");

  /* Sessions are paginated in the UI (20 per page, newest first — the API
     already returns them newest first). The current session is pinned above
     the paged list so it is always visible, never buried on a later page. */
  const currentSession = data?.sessions.find(session => session.current);
  const otherSessions = (data?.sessions ?? []).filter(session => !session.current);
  const sessionPageCount = Math.max(1, Math.ceil(otherSessions.length / SESSIONS_PER_PAGE));
  const safeSessionPage = Math.min(sessionPage, sessionPageCount - 1);
  const pageSessions = otherSessions.slice(safeSessionPage * SESSIONS_PER_PAGE, safeSessionPage * SESSIONS_PER_PAGE + SESSIONS_PER_PAGE);

  useEffect(() => {
    let mounted = true;
    loadAccount().then(value => { if (mounted) setData(value); }).catch(err => { if (mounted) setError(displayError(err)); });
    return () => { mounted = false; };
  }, []);

  async function run(work: () => Promise<unknown>, message: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await work();
      setData(await loadAccount());
      setNotice(message);
      return true;
    } catch (err) {
      setError(displayError(err));
      return false;
    } finally { setBusy(false); }
  }

  function saveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void run(async () => {
      await apiPatchJson("/account", {
        timezone: fields.get("timezone"), daily_text_limit: Number(fields.get("daily_text_limit")),
        daily_image_limit: Number(fields.get("daily_image_limit")),
      });
      clearSessionCache();
    }, "Account preferences saved.");
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    if (fields.get("new_password") !== fields.get("confirm_password")) {
      setError("The new password and its confirmation do not match.");
      return;
    }
    const ok = await run(() => apiPostJson("/account/password", {
      password: fields.get("password"), new_password: fields.get("new_password"), code: fields.get("code") || "",
    }), "Password changed. Your other sessions have been signed out.");
    if (ok) { form.reset(); setNewPassword(""); }
  }

  async function changeAuthenticator(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const body = { password: fields.get("password"), code: fields.get("code") || "" };
    if (data?.settings.totp_enabled) {
      if (await run(() => apiPostJson("/account/totp/disable", body), "Authenticator disabled.")) {
        setRecovery([]);
        form.reset();
      }
    } else if (setup) {
      if (await run(async () => {
        const result: unknown = await apiPostJson("/account/totp/confirm", body);
        const codes = isRec(result) && Array.isArray(result.recovery_codes)
          ? result.recovery_codes.filter((c): c is string => typeof c === "string")
          : [];
        if (!codes.length) {
          throw new Error("The authenticator was enabled but no recovery codes came back — check Security before relying on it.");
        }
        setRecovery(codes);
        setSetup(null);
      }, "Authenticator enabled. Save the recovery codes below.")) form.reset();
    } else {
      if (await run(async () => {
        const result: unknown = await apiPostJson("/account/totp/setup", body);
        if (!isRec(result) || typeof result.secret !== "string" || !result.secret) {
          throw new Error("Authenticator setup could not start — try again in a moment.");
        }
        setSetup({
          secret: result.secret.slice(0, 500),
          uri: typeof result.uri === "string" ? result.uri.slice(0, 1000) : "",
        });
      }, "Add the setup key to your authenticator.")) form.reset();
    }
  }

  return <div className="min-w-0 space-y-5">
    <h1 className="text-2xl font-semibold">Account</h1>
    <SettingsFinder />
    {notice && <p className="rounded-lg bg-[color-mix(in_srgb,var(--success)_10%,transparent)] p-3 text-sm text-success" role="status">{notice}</p>}
    {data && data.dropped > 0 && <p className="rounded-lg bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm text-warning" role="alert">{droppedNote(data.dropped, "account record")}</p>}
    {copied && <p className="text-sm text-muted" role="status">{copied}</p>}
    {error && <p className="rounded-lg bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger" role="alert">{error}</p>}
    {!data ? <div className={card}>{error ? <button className={secondary} onClick={() => void run(async () => {}, "Account loaded.")}>Retry</button> : <ListSkeleton label="Loading account settings…" rows={3} />}</div> : (
      /* One tab at a time: the page used to stack all five account sections
         into one long scroll. Tabs group them as Profile & usage / Security /
         Sessions & activity; keepMounted keeps every form mounted so
         switching tabs never wipes what the user typed. Every form and
         action below is unchanged. */
      <SectionTabs
        keepMounted
        urlTabParam="tab"
        defaultTab="profile"
        tabs={[
          {
            id: "profile",
            label: "Profile & usage",
            content: (
        <div className="grid items-start gap-4 lg:grid-cols-2">
        <form onSubmit={saveSettings} className={card}>
          <h2 className="text-lg font-semibold">Timezone and usage</h2>
          <label className="block text-sm">Account timezone<input name="timezone" className={input} defaultValue={data.settings.timezone} required spellCheck={false} maxLength={64} list="suggested-zones" /></label>
          <datalist id="suggested-zones">{["America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "UTC", "Europe/London", "Europe/Paris", "Asia/Tokyo", "Australia/Sydney"].map(zone => <option key={zone} value={zone} />)}</datalist>
          <p className="text-sm text-muted">Use an IANA timezone such as America/New_York. Daily limits reset at local midnight.</p>
          <p className="text-sm text-foreground/75">Used today: {data.settings.daily_text_used} text requests and {data.settings.daily_image_used} images.</p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="text-sm">Text generations per day<input name="daily_text_limit" className={input} type="number" min={0} max={data.settings.is_admin ? 10000 : data.settings.daily_text_limit} defaultValue={data.settings.daily_text_limit} required /></label>
            <label className="text-sm">Images per day<input name="daily_image_limit" className={input} type="number" min={0} max={data.settings.is_admin ? 1000 : data.settings.daily_image_limit} defaultValue={data.settings.daily_image_limit} required /></label>
          </div>
          <button disabled={busy} className={action}>Save preferences</button>
        </form>
        <section className={card} aria-labelledby="usage-heading">
          <h2 id="usage-heading" className="text-lg font-semibold">Usage today</h2>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-muted">Text generations</dt><dd className="mt-1 text-xl font-semibold">{data.settings.daily_text_used} <span className="text-sm font-normal text-muted">/ {data.settings.daily_text_limit}</span></dd></div>
            <div><dt className="text-muted">Images</dt><dd className="mt-1 text-xl font-semibold">{data.settings.daily_image_used} <span className="text-sm font-normal text-muted">/ {data.settings.daily_image_limit}</span></dd></div>
          </dl>
          <p className="text-sm text-muted">Limits reset at local midnight ({data.settings.timezone}). {data.settings.is_admin ? "Raise them in the form if agents are hitting the cap." : "You can lower your limits here; only an administrator can raise them."}</p>
        </section>
        <section className={card} aria-labelledby="appearance-heading">
          <h2 id="appearance-heading" className="text-lg font-semibold">Appearance</h2>
          <p className="text-sm text-muted">Choose light, dark, or follow your device. Your choice is saved on this device.</p>
          <ThemeToggle />
          <div className="mt-4 border-t border-stroke pt-4">
            <LanguageToggle />
          </div>
        </section>
        </div>
            ),
          },
          {
            id: "ai",
            label: "AI writing",
            content: (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <AiSettingsPanel />
        </div>
            ),
          },
          {
            id: "api-keys",
            label: "API keys",
            content: (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <ApiKeysPanel />
        </div>
            ),
          },
          {
            id: "backup",
            label: "Backup & app",
            content: <BackupPanel />,
          },
          {
            id: "security",
            label: "Security",
            content: (
        <div className="grid items-start gap-4 lg:grid-cols-2">
        <form onSubmit={savePassword} className={card}>
          <h2 className="text-lg font-semibold">Change password</h2>
          <label className="block text-sm">Current password<input name="password" type="password" autoComplete="current-password" required className={input} /></label>
          <label className="block text-sm">New password<input name="new_password" type="password" autoComplete="new-password" minLength={12} maxLength={1024} required className={input} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} aria-describedby="password-strength" /></label>
          {newPassword ? <p id="password-strength" className="text-sm text-muted" role="status">{passwordStrength(newPassword).label} · {newPassword.length} characters. Changing it signs out your other sessions.</p> : <p id="password-strength" className="text-sm text-muted">At least 12 characters. Changing it signs out your other sessions.</p>}
          <label className="block text-sm">Confirm new password<input name="confirm_password" type="password" autoComplete="new-password" minLength={12} maxLength={1024} required className={input} /></label>
          {data.settings.totp_enabled && <label className="block text-sm">Authenticator or recovery code<input name="code" autoComplete="one-time-code" required className={input} /></label>}
          <button disabled={busy} className={action}>Change password</button>
        </form>
        <form onSubmit={changeAuthenticator} className={card}>
        <h2 className="text-lg font-semibold">Two-step verification</h2>
        <p className="text-sm text-muted">{data.settings.totp_enabled ? "Your account uses an authenticator code at sign-in." : "Use an authenticator app to require a code at sign-in."}</p>
        {setup && <div className="rounded-xl bg-inset p-3 text-sm">Enter this key in your authenticator app, then enter its six-digit code.<code className="mt-2 block break-all rounded bg-inset-2 p-2">{setup.secret}</code><button type="button" className={`${secondary} mt-2`} onClick={() => void copyText(setup.secret).then((ok) => setCopied(ok ? "Setup key copied." : "Copy failed — select the key and copy it manually."))}>Copy setup key</button></div>}
        {recovery.length > 0 && <div className="rounded-xl bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm text-warning">
          <p>Save these single-use recovery codes somewhere private. You can see them here only once.</p>
          <ul className="my-3 grid gap-2 sm:grid-cols-2">{recovery.map(code => <li key={code}><code>{code}</code></li>)}</ul>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={secondary} onClick={() => void copyText(recovery.join("\n")).then((ok) => setCopied(ok ? "Recovery codes copied." : "Copy failed — save them manually."))}>Copy all codes</button>
            <button type="button" className={secondary} onClick={() => { const url = URL.createObjectURL(new Blob([recovery.join("\n") + "\n"], { type: "text/plain" })); const a = document.createElement("a"); a.href = url; a.download = "agentic-panel-recovery-codes.txt"; a.click(); URL.revokeObjectURL(url); }}>Download codes (.txt)</button>
            <button type="button" className={secondary} onClick={() => setRecovery([])}>Hide codes</button>
          </div>
        </div>}
        <label className="block max-w-md text-sm">Current password<input name="password" type="password" autoComplete="current-password" required className={input} /></label>
        {(setup || data.settings.totp_enabled) && <label className="block max-w-md text-sm">{setup ? "Authenticator code" : "Authenticator or recovery code"}<input name="code" autoComplete="one-time-code" required className={input} /></label>}
        <button disabled={busy} className={action}>{data.settings.totp_enabled ? "Disable authenticator" : setup ? "Confirm authenticator" : "Set up authenticator"}</button>
      </form>
        </div>
            ),
          },
          {
            id: "sessions",
            label: "Sessions & activity",
            content: (
        <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
      <section className={card} aria-labelledby="sessions-heading">
        <h2 id="sessions-heading" className="text-lg font-semibold">Active sessions</h2>
        <p className="text-sm text-muted">{otherSessions.length === 0 ? "Only this device is signed in." : `${otherSessions.length} other session${otherSessions.length === 1 ? "" : "s"} signed in. Revoking one signs that device out immediately.`}</p>
        {otherSessions.length > 0 && (confirmRevokeOthers ? (
          <div className="flex flex-wrap items-center gap-2 rounded-lg bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm">
            <span>Sign out all {otherSessions.length} other session{otherSessions.length === 1 ? "" : "s"}? This device stays signed in.</span>
            <button type="button" className={action} disabled={busy} onClick={() => { setConfirmRevokeOthers(false); void run(() => apiPostJson("/account/sessions/revoke-others", {}), "All other sessions signed out."); }}>Yes, sign them out</button>
            <button type="button" className={secondary} disabled={busy} onClick={() => setConfirmRevokeOthers(false)}>Cancel</button>
          </div>
        ) : (
          <button type="button" className={secondary} disabled={busy} onClick={() => setConfirmRevokeOthers(true)}>Sign out all other devices</button>
        ))}
        {currentSession && <ul className="divide-y divide-stroke"><SessionRow session={currentSession} timeZone={data.settings.timezone} busy={busy} onRevoke={id => void run(() => apiDeleteJson(`/account/sessions/${id}`), "Session revoked.")} /></ul>}
        <ul className="divide-y divide-stroke">{pageSessions.map(session => <SessionRow key={session.id} session={session} timeZone={data.settings.timezone} busy={busy} onRevoke={id => void run(() => apiDeleteJson(`/account/sessions/${id}`), "Session revoked.")} />)}</ul>
        <div className="flex items-center justify-between gap-3 pt-1">
          <button type="button" className={`${secondary} shrink-0 whitespace-nowrap`} disabled={busy || safeSessionPage === 0} onClick={() => setSessionPage(safeSessionPage - 1)}>Previous</button>
          <p className="text-center text-sm text-muted" aria-live="polite">Page {safeSessionPage + 1} of {sessionPageCount}{otherSessions.length > 0 ? ` · ${otherSessions.length} other session${otherSessions.length === 1 ? "" : "s"}` : ""}</p>
          <button type="button" className={`${secondary} shrink-0 whitespace-nowrap`} disabled={busy || safeSessionPage >= sessionPageCount - 1} onClick={() => setSessionPage(safeSessionPage + 1)}>Next</button>
        </div>
      </section>
      <section className={card} aria-labelledby="security-heading">
        <h2 id="security-heading" className="text-lg font-semibold">Recent security activity</h2>
        {data.events.length ? <ul className="divide-y divide-stroke">{data.events.slice(0, 12).map(event => <li key={event.id} className="flex flex-wrap justify-between gap-2 py-2 text-sm"><span>{securityEventLabel(event.event_type)}</span><time className="text-muted" dateTime={event.created_at}>{dateLabel(event.created_at, data.settings.timezone)}</time></li>)}</ul> : <p className="text-sm text-muted">No security events yet. Sign-ins and account changes will be listed here.</p>}
      </section>
        </div>
            ),
          },
        ]}
      />
    )}
    <nav aria-label="Legal" className="flex flex-wrap gap-x-5 gap-y-1 pt-1 text-xs text-muted">
      <Link href="/privacy" className="inline-flex min-h-11 items-center hover:text-foreground">Privacy Policy</Link>
      <Link href="/terms" className="inline-flex min-h-11 items-center hover:text-foreground">Terms of Service</Link>
      <Link href="/data-deletion" className="inline-flex min-h-11 items-center hover:text-foreground">Data Deletion</Link>
    </nav>
  </div>;
}
