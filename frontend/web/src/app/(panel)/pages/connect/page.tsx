"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { TopBar } from "@/components/TopBar";
import { apiGetJson, apiPostJson } from "@/lib/api";

type DiscoveredPage = { page_id: string; page_name?: string | null };
type ConnectedPage = { id: number; page_id: string; page_name?: string | null };

function connectionError(cause: unknown, fallback: string, token: string) {
  if (!(cause instanceof Error) || !cause.message.trim()) return fallback;
  // The api helpers already throw plain language; just make sure a
  // pasted token can never echo back into the page.
  const message = cause.message.slice(0, 500);
  return token ? message.replaceAll(token, "[hidden]") : message;
}

export default function ConnectPage() {
  const router = useRouter();
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const [mode, setMode] = useState<"discover" | "manual">("discover");
  const [pageId, setPageId] = useState("");
  const [pageName, setPageName] = useState("");
  const [pageToken, setPageToken] = useState("");
  const [userToken, setUserToken] = useState("");
  const [discovered, setDiscovered] = useState<DiscoveredPage[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<"discover" | "connect" | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [oauth, setOauth] = useState<"loading" | "configured" | "unavailable">("loading");
  const [oauthBusy, setOauthBusy] = useState(false);
  const [oauthError, setOauthError] = useState("");
  // Arriving from a Page's "Reconnect" button: ?reconnect=<page_id>&name=…
  const [reconnect, setReconnect] = useState<{ pageId: string; name: string } | null>(null);
  const [discoveredQuery, setDiscoveredQuery] = useState("");
  const [showTokens, setShowTokens] = useState(false);
  const [partial, setPartial] = useState<string[]>([]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const pageIdParam = params.get("reconnect");
    if (!pageIdParam) return;
    const apply = window.setTimeout(() => {
      setReconnect({ pageId: pageIdParam, name: params.get("name") || "" });
      // Prefill the manual form for the same Page, in case Facebook Login
      // is unavailable and they reconnect with a token instead.
      setPageId(pageIdParam);
      if (params.get("name")) setPageName(params.get("name") || "");
    }, 0);
    return () => window.clearTimeout(apply);
  }, []);

  useEffect(() => {
    let cancelled = false;
    apiGetJson<{ configured: boolean }>("/pages/facebook/oauth/status")
      .then(({ configured }) => {
        if (!cancelled) setOauth(configured ? "configured" : "unavailable");
      })
      .catch(() => {
        if (!cancelled) setOauth("unavailable");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function startFacebookLogin() {
    if (oauthBusy || busy) return;
    setOauthError("");
    setOauthBusy(true);
    try {
      const { authorization_url } = await apiPostJson<{ authorization_url: string }>("/pages/facebook/oauth/start", {
        user_id: userId,
      });
      if (!authorization_url) throw new Error("Missing authorization URL");
      window.location.assign(authorization_url);
      // Keep the button in its busy state while the browser navigates away.
    } catch (cause) {
      setOauthError(connectionError(cause, "Facebook Login could not be started. Try again, or use one of the options below.", ""));
      setOauthBusy(false);
    }
  }

  function switchMode(next: typeof mode) {
    setMode(next);
    setError("");
    setStatus("");
    setUserToken("");
    setPageToken("");
    setDiscovered([]);
    setSelected(new Set());
    setDiscoveredQuery("");
    setPartial([]);
  }

  function openConnections() {
    setPageToken("");
    setUserToken("");
    router.push("/pages?connected=1");
    router.refresh();
  }

  async function discover(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setStatus("");
    setDiscovered([]);
    setSelected(new Set());
    setBusy("discover");
    try {
      const { pages } = await apiPostJson<{ pages: DiscoveredPage[] }>("/pages/facebook/discover", {
        user_access_token: userToken.trim(),
      });
      setDiscovered(pages);
      setDiscoveredQuery("");
      setPartial([]);
      if (reconnect && pages.some((pg) => pg.page_id === reconnect.pageId)) {
        setSelected(new Set([reconnect.pageId]));
      }
      if (reconnect && pages.length && !pages.some((pg) => pg.page_id === reconnect.pageId)) {
        setError(`The Page you are reconnecting (${reconnect.name || reconnect.pageId}) was not returned for this token. Sign in / use a token for the Facebook account that admins that Page — connecting a different Page will not fix it.`);
      }
      setStatus(pages.length ? `${pages.length} Facebook Pages found. Select the Pages you want to connect.` : "No Pages came back for that token. Check that you pasted the right access token and that it is allowed to manage your Pages.");
    } catch (cause) {
      setError(connectionError(cause, "Your Pages could not be loaded. Check that you pasted the right access token and that it is allowed to manage your Pages.", userToken.trim()));
    } finally {
      setBusy(null);
    }
  }

  async function connectSelected() {
    if (!selected.size || busy) return;
    setError("");
    setStatus("");
    setBusy("connect");
    try {
      const { pages, skipped_page_ids } = await apiPostJson<{ pages: ConnectedPage[]; skipped_page_ids?: string[] }>("/pages/facebook/connect-from-user-token", {
        user_id: userId,
        user_access_token: userToken.trim(),
        page_ids: [...selected],
      });
      const skipped = skipped_page_ids ?? [];
      if (pages.length && !skipped.length) openConnections();
      else if (pages.length) {
        // Partial success must not look like a full one (wave 34).
        setPartial(skipped);
        setStatus(`Connected ${pages.length} of ${selected.size} selected Pages. Facebook did not give access to: ${skipped.join(", ")}. Check that your token is allowed to manage them, then try those again.`);
        setSelected(new Set(skipped));
      } else setError("Facebook did not give access to the selected Pages. Check that your token is allowed to manage them, then try again.");
    } catch (cause) {
      setError(connectionError(cause, "Could not connect the selected Pages.", userToken.trim()));
    } finally {
      setBusy(null);
    }
  }

  async function connectManual(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setBusy("connect");
    try {
      await apiPostJson("/pages/connect", {
        user_id: userId,
        platform: "facebook",
        page_id: pageId.trim(),
        access_token: pageToken.trim(),
        page_name: pageName.trim() || null,
      });
      openConnections();
    } catch (cause) {
      setError(connectionError(cause, "Could not connect this Page.", pageToken.trim()));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      <TopBar title={reconnect ? "Reconnect a Facebook Page" : "Connect Facebook Pages"} right={<Link href="/pages" className="action">Back to connections</Link>} />
      {reconnect ? (
        <p role="status" className="panel max-w-2xl break-words text-sm">
          Reconnecting <strong>{reconnect.name || `Page ${reconnect.pageId}`}</strong>: sign in with Facebook
          below and pick this same Page again. Nothing is removed — its agents, influencers and drafts stay linked,
          and posting resumes once it is reconnected.
        </p>
      ) : null}
      <ol className="flex flex-wrap gap-2 text-xs" aria-label="How connecting works">
        {["1 · Sign in with Facebook (recommended)", "2 · Pick which Pages to connect", "3 · Set language, Stories and Instagram defaults on the Pages screen"].map((step) => (
          <li key={step} className="rounded-full border border-stroke px-3 py-1.5 text-muted">{step}</li>
        ))}
      </ol>
      <p className="max-w-2xl text-sm text-muted">
        Instagram connects only when a professional (business or creator) Instagram account is linked to the
        Facebook Page in Meta. Nothing publishes just because you connect a Page — agents publish only
        what you set them up to publish, and you can require approval first.
      </p>
      <div className="panel max-w-2xl space-y-4" aria-busy={oauth === "loading" || oauthBusy}>
        <div className="space-y-2">
          <h2 className="break-words text-base font-medium">Connect with Facebook</h2>
          <p className="text-sm text-muted">
            Sign in with Facebook to connect all your Facebook Pages and their linked Instagram accounts at once.
            You choose which Pages to connect — nothing is connected until you confirm.
          </p>
        </div>
        {oauth === "unavailable" ? (
          <p role="status" className="text-sm text-muted-2">
            Facebook Login isn&apos;t set up on this server yet. Use one of the options below instead.
          </p>
        ) : (
          <button
            type="button"
            className="action action-primary w-full sm:w-auto"
            disabled={oauth !== "configured" || oauthBusy || !!busy}
            onClick={() => void startFacebookLogin()}
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5 shrink-0" fill="currentColor">
              <path d="M13.5 21v-7h2.4l.4-3h-2.8V9.1c0-.9.3-1.5 1.6-1.5h1.3V4.9c-.3 0-1.1-.1-2.1-.1-2.1 0-3.6 1.3-3.6 3.7V11H8.2v3h2.5v7h2.8Z" />
            </svg>
            {oauth === "loading" ? "Checking Facebook Login…" : oauthBusy ? "Opening Facebook…" : reconnect ? "Reconnect with Facebook" : "Connect with Facebook"}
          </button>
        )}
        {oauthError ? <p role="alert" className="break-words text-sm text-danger">{oauthError}</p> : null}
        <div className="space-y-2 text-sm text-muted">
          <h3 className="font-medium text-foreground">What you are granting</h3>
          <p>Facebook Login asks Meta for exactly these permissions, each for one job:</p>
          <ul className="list-disc space-y-1 pl-5">
            <li><strong className="text-foreground">See the Pages you manage</strong> (pages_show_list) — so you can pick which Pages to connect.</li>
            <li><strong className="text-foreground">Read Page posts, comments and insights</strong> (pages_read_engagement) — for the comments inbox and analytics.</li>
            <li><strong className="text-foreground">Publish posts and photos</strong> (pages_manage_posts) — only the content your agents create or schedule for a Page you connected.</li>
            <li><strong className="text-foreground">Reply to comments</strong> (pages_manage_engagement) — when comment replies are turned on for an agent.</li>
            <li><strong className="text-foreground">See the linked Instagram account</strong> (instagram_basic) and <strong className="text-foreground">publish to it</strong> (instagram_content_publish) — for cross-posting to the Instagram professional account linked to your Page.</li>
          </ul>
          <p>
            We do <strong className="text-foreground">not</strong> ask for your Facebook or Instagram password,
            access to your personal profile or friends, or permission to send Messenger/Instagram
            direct messages. Page access tokens are stored encrypted on the server and never shown
            in your browser. You can disconnect a Page here at any time (its stored token is deleted)
            or revoke the app in your Facebook settings. Content your agents publish may be
            AI-generated — you stay in control of each agent and can require approval before publishing.
          </p>
          <p className="flex flex-wrap gap-x-4 gap-y-1">
            <Link href="/privacy" className="underline underline-offset-4">Privacy Policy</Link>
            <Link href="/terms" className="underline underline-offset-4">Terms of Service</Link>
            <Link href="/data-deletion" className="underline underline-offset-4">Data Deletion</Link>
          </p>
        </div>
      </div>
      <div className="panel max-w-2xl space-y-5" aria-busy={busy !== null}>
        <h2 className="break-words text-base font-medium">{oauth === "unavailable" ? "Connect with an access token" : "Other ways to connect"}</h2>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Connection method">
          <button type="button" className={`action ${mode === "discover" ? "action-primary" : ""}`} aria-pressed={mode === "discover"} disabled={!!busy} onClick={() => switchMode("discover")}>Discover Pages</button>
          <button type="button" className={`action ${mode === "manual" ? "action-primary" : ""}`} aria-pressed={mode === "manual"} disabled={!!busy} onClick={() => switchMode("manual")}>Connect manually</button>
        </div>
        {mode === "discover" ? (
          <ol className="flex flex-wrap items-center gap-1.5 text-xs" aria-label="Connection progress">
            {["Paste token", "Pick pages", "Connect"].map((label, i) => {
              const current = discovered.length ? (selected.size ? 2 : 1) : 0;
              const state = i < current ? "done" : i === current ? "current" : "todo";
              return (
                <li key={label} className="flex items-center gap-1.5">
                  {i > 0 ? <span className="h-px w-3 bg-surface-3" aria-hidden="true" /> : null}
                  <span
                    aria-current={state === "current" ? "step" : undefined}
                    className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                      state === "current"
                        ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] font-semibold text-success"
                        : state === "done"
                          ? "border-stroke-2 bg-surface text-foreground/70"
                          : "border-stroke text-muted"
                    }`}
                  >
                    <span aria-hidden="true" className={`flex h-5 w-5 items-center justify-center rounded-full text-xs font-bold ${state === "current" ? "bg-[var(--accent-2)] text-[var(--background)]" : state === "done" ? "bg-surface-3 text-foreground" : "bg-surface-2 text-muted"}`}>
                      {state === "done" ? "✓" : i + 1}
                    </span>
                    {label}
                  </span>
                </li>
              );
            })}
          </ol>
        ) : null}
        {mode === "discover" ? (
          <>
            <form className="space-y-4" onSubmit={discover}>
              <label className="block text-sm">
                Facebook user access token
                <input type={showTokens ? "text" : "password"} className="field mt-2" value={userToken} required maxLength={8192} autoComplete="off" spellCheck={false} disabled={!!busy} onChange={(event) => {
                  setUserToken(event.target.value);
                  setDiscovered([]);
                  setSelected(new Set());
                  setStatus("");
                  setError("");
                }} />
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <button className="action min-h-11" disabled={!!busy || !userToken.trim()}>{busy === "discover" ? "Fetching Pages…" : "Fetch my Pages"}</button>
                <button type="button" className="action min-h-11" aria-pressed={showTokens} onClick={() => setShowTokens((v) => !v)}>
                  {showTokens ? "Hide token" : "Show token"}
                </button>
              </div>
              <p className="text-xs text-muted-2">
                The token is used once to list your Pages and is not stored. This token flow does not check
                Instagram — use Facebook Login above to record linked Instagram accounts.
              </p>
            </form>
            {discovered.length ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-end gap-2">
                  <label className="min-w-0 flex-1 text-sm">
                    Search found Pages
                    <input className="field mt-1 min-h-11" type="search" value={discoveredQuery}
                      placeholder="Page name or ID"
                      onChange={(e) => setDiscoveredQuery(e.target.value)}
                      onKeyDown={(e) => { if (e.key === "Escape") setDiscoveredQuery(""); }} />
                  </label>
                  <button type="button" className="action min-h-11" disabled={!!busy}
                    onClick={() => setSelected(new Set(discovered.map((pg) => pg.page_id)))}>Select all</button>
                  <button type="button" className="action min-h-11" disabled={!!busy || !selected.size}
                    onClick={() => setSelected(new Set())}>Clear</button>
                </div>
                <p role="status" className="text-xs text-muted">
                  {selected.size} of {discovered.length} selected
                  {reconnect && selected.has(reconnect.pageId) ? " · includes the Page you are reconnecting" : ""}
                </p>
                <fieldset className="space-y-2" disabled={!!busy}>
                  <legend className="mb-2 text-sm font-medium">Managed Pages</legend>
                  {discovered
                    .filter((page) => {
                      const q = discoveredQuery.trim().toLowerCase();
                      return !q || (page.page_name || "").toLowerCase().includes(q) || page.page_id.includes(q);
                    })
                    .map((page) => (
                    <label key={page.page_id} className="flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-lg border border-stroke px-3 py-2 text-sm">
                      <input type="checkbox" className="h-5 w-5 shrink-0" checked={selected.has(page.page_id)} onChange={(event) => {
                        const checked = event.target.checked;
                        setSelected((current) => {
                          const next = new Set(current);
                          if (checked) next.add(page.page_id);
                          else next.delete(page.page_id);
                          return next;
                        });
                      }} />
                      <span className="min-w-0 break-words">{page.page_name || page.page_id}</span>
                    </label>
                  ))}
                </fieldset>
                {discoveredQuery && !discovered.some((page) => (page.page_name || "").toLowerCase().includes(discoveredQuery.trim().toLowerCase()) || page.page_id.includes(discoveredQuery.trim())) ? (
                  <p role="status" className="text-sm text-muted">No found Page matches “{discoveredQuery}”.</p>
                ) : null}
                <button type="button" className="action action-primary min-h-11" disabled={!!busy || !selected.size} onClick={() => void connectSelected()}>
                  {busy === "connect" ? "Connecting…" : `Connect ${selected.size} selected Page${selected.size === 1 ? "" : "s"}`}
                </button>
                {partial.length ? (
                  <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
                    <Link href="/influencers/new" className="font-medium underline underline-offset-4">Create your first influencer with the connected Page</Link>
                    <Link href="/pages" className="underline underline-offset-4">View the Pages that did connect</Link>
                  </p>
                ) : null}
              </div>
            ) : null}
          </>
        ) : (
          <form className="space-y-4" onSubmit={connectManual}>
            <label className="block text-sm">Facebook Page ID (numbers only)<input className="field mt-2" value={pageId} onChange={(event) => setPageId(event.target.value.trim())} inputMode="numeric" pattern="[0-9]{1,32}" maxLength={32} required disabled={!!busy} aria-describedby="manual-page-id-hint" /></label>
            <p id="manual-page-id-hint" className="text-xs text-muted-2">The numeric ID from the Page&apos;s About / Page transparency section — not the Page name or username.</p>
            <label className="block text-sm">Page access token<input type={showTokens ? "text" : "password"} className="field mt-2" value={pageToken} onChange={(event) => setPageToken(event.target.value)} autoComplete="off" spellCheck={false} maxLength={8192} required disabled={!!busy} /></label>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="action min-h-11" aria-pressed={showTokens} onClick={() => setShowTokens((v) => !v)}>
                {showTokens ? "Hide token" : "Show token"}
              </button>
              <p className="text-xs text-muted-2">Manual connect stores this Page token encrypted. It does not check Instagram.</p>
            </div>
            <label className="block text-sm">Page name (optional)<input className="field mt-2" value={pageName} onChange={(event) => setPageName(event.target.value)} maxLength={255} disabled={!!busy} /></label>
            <button className="action action-primary" disabled={!!busy || !pageId.trim() || !pageToken.trim()}>{busy === "connect" ? "Connecting…" : "Connect Page"}</button>
          </form>
        )}
        {status ? <p role="status" className="text-sm text-muted">{status}</p> : null}
        {error ? <p role="alert" className="break-words text-sm text-danger">{error}</p> : null}
        <p className="text-xs text-muted-2">Reconnect a Page with a replacement access token to update its saved credentials.</p>
      </div>
    </div>
  );
}
