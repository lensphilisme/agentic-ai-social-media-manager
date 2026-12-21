"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { TopBar } from "@/components/TopBar";
import { apiPostJson } from "@/lib/api";

type OAuthPage = {
  page_id: string;
  page_name: string | null;
  instagram_id: string | null;
  instagram_username: string | null;
  already_connected: boolean;
};

type ConnectedPage = {
  id: number;
  user_id: number;
  platform: string;
  page_id: string;
  page_name: string | null;
  instagram_id: string | null;
  instagram_username: string | null;
};

type Failure = { title: string; message: string };

function apiDetail(cause: unknown): { status: number | null; detail: string | null } {
  if (!(cause instanceof Error)) return { status: null, detail: null };
  const match = cause.message.match(/^API (\d+): ([\s\S]*)$/);
  if (!match) return { status: null, detail: null };
  try {
    const { detail } = JSON.parse(match[2]) as { detail?: unknown };
    return { status: Number(match[1]), detail: typeof detail === "string" ? detail.slice(0, 500) : null };
  } catch {
    return { status: Number(match[1]), detail: null };
  }
}

function isExpiredHandle(cause: unknown): boolean {
  const { status, detail } = apiDetail(cause);
  if (status === 410) return true;
  return !!detail && /expired|handle[^.]*?(invalid|not found|unknown)|invalid[^.]*?handle/i.test(detail);
}

const EXPIRED_FAILURE: Failure = {
  title: "This connection session expired",
  message: "The Facebook sign-in took too long or was already used. Start again and pick your Pages right after signing in.",
};

export default function FacebookConnectCallbackPage() {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);
  const [phase, setPhase] = useState<"loading" | "failed" | "select" | "success">("loading");
  const [failure, setFailure] = useState<Failure | null>(null);
  const [handle, setHandle] = useState("");
  const [pages, setPages] = useState<OAuthPage[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState("");
  const [connected, setConnected] = useState<ConnectedPage[]>([]);
  const [skippedIds, setSkippedIds] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  // The OAuth code is single-use: never let a remount / strict-mode double
  // effect exchange it twice.
  const startedRef = useRef(false);

  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;

    // Read params straight from the URL (avoids a Suspense boundary for
    // useSearchParams), then scrub code/state out of the address bar.
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const error = params.get("error");
    const errorDescription = params.get("error_description");
    window.history.replaceState(null, "", window.location.pathname);

    type Outcome = { failure: Failure } | { handle: string; pages: OAuthPage[] };
    const run = async (): Promise<Outcome> => {
      if (error) {
        return {
          failure:
            error === "access_denied"
              ? {
                  title: "Facebook sign-in cancelled",
                  message: "No Pages were connected. To connect your Pages and their linked Instagram accounts, start again and approve the requested permissions.",
                }
              : {
                  title: "Facebook sign-in didn't finish",
                  message: errorDescription?.slice(0, 500) || "Facebook returned an error and no Pages were connected. Please try again.",
                },
        };
      }
      if (!code || !state) {
        return {
          failure: {
            title: "This link is incomplete",
            message: "The Facebook sign-in link is missing its code. Start the connection again from the connect page.",
          },
        };
      }
      try {
        return await apiPostJson<{ handle: string; pages: OAuthPage[] }>("/pages/facebook/oauth/complete", {
          user_id: userId,
          code,
          state,
        });
      } catch (cause) {
        if (isExpiredHandle(cause)) return { failure: EXPIRED_FAILURE };
        const { detail } = apiDetail(cause);
        return {
          failure: {
            title: "Couldn't finish connecting",
            message: detail || "Facebook sign-in finished, but your Pages couldn't be loaded. Please start again.",
          },
        };
      }
    };

    void run().then((outcome) => {
      if ("failure" in outcome) {
        setFailure(outcome.failure);
        setPhase("failed");
        return;
      }
      setHandle(outcome.handle);
      setPages(outcome.pages);
      // Preselect every Page, including already-connected ones: the goal is
      // connect-all, and reconnecting refreshes a Page's saved credentials
      // and Instagram link. Unchecking is one tap.
      setSelected(new Set(outcome.pages.map((page) => page.page_id)));
      setPhase("select");
    });
    // userId is a stable env-derived constant; the ref guard above is what
    // keeps this single-run.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function connectSelected() {
    if (!selected.size || connecting) return;
    setConnectError("");
    setConnecting(true);
    try {
      const result = await apiPostJson<{ pages: ConnectedPage[]; skipped_page_ids?: string[] }>("/pages/facebook/oauth/connect", {
        user_id: userId,
        handle,
        page_ids: selected.size === pages.length ? null : [...selected],
      });
      setConnected(result.pages);
      setSkippedIds(result.skipped_page_ids ?? []);
      setPhase("success");
    } catch (cause) {
      if (isExpiredHandle(cause)) {
        setFailure(EXPIRED_FAILURE);
        setPhase("failed");
      } else {
        const { detail } = apiDetail(cause);
        setConnectError(detail || "Could not connect the selected Pages. Please try again.");
      }
    } finally {
      setConnecting(false);
    }
  }

  const allSelected = pages.length > 0 && selected.size === pages.length;

  return (
    <div className="space-y-6">
      <TopBar title="Connect with Facebook" right={<Link href="/pages" className="action">Back to connections</Link>} />

      {phase === "loading" ? (
        <div className="panel max-w-2xl space-y-4" aria-busy="true">
          <h2 className="break-words text-base font-medium">Finishing Facebook sign-in…</h2>
          <p role="status" className="text-sm text-muted">Fetching your Facebook Pages and their linked Instagram accounts.</p>
          <div aria-hidden="true" className="skeleton h-11 rounded-lg bg-surface-2" />
          <div aria-hidden="true" className="skeleton h-11 rounded-lg bg-surface-2" />
        </div>
      ) : null}

      {phase === "failed" && failure ? (
        <div className="panel max-w-2xl space-y-4">
          <h2 className="break-words text-base font-medium">{failure.title}</h2>
          <p role="alert" className="break-words text-sm text-muted">{failure.message}</p>
          <Link href="/pages/connect" className="action action-primary w-full sm:w-auto">Start again</Link>
        </div>
      ) : null}

      {phase === "select" && pages.length === 0 ? (
        <div className="panel max-w-2xl space-y-4">
          <h2 className="break-words text-base font-medium">No Pages found</h2>
          <p className="text-sm text-muted">Facebook didn&apos;t return any Pages for this account. To connect a Page:</p>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted">
            <li className="break-words">Sign in with the Facebook account that is an <strong className="text-foreground/85">admin</strong> of the Page.</li>
            <li className="break-words">Approve all the requested permissions, including access to your Page list — skipping any of them hides your Pages.</li>
            <li className="break-words">For Instagram, the account must be a professional (business or creator) account linked to the Facebook Page.</li>
          </ul>
          <Link href="/pages/connect" className="action action-primary w-full sm:w-auto">Try again</Link>
        </div>
      ) : null}

      {phase === "select" && pages.length > 0 ? (
        <div className="panel max-w-2xl space-y-5" aria-busy={connecting}>
          <div className="space-y-2">
            <h2 className="break-words text-base font-medium">Choose Pages to connect</h2>
            <p className="text-sm text-muted">
              Found {pages.length} Facebook {pages.length === 1 ? "Page" : "Pages"}
              {` · ${pages.filter((pg) => pg.instagram_username).length} with Instagram linked`}
              {` · ${pages.filter((pg) => pg.already_connected).length} already connected (reconnecting refreshes their credentials)`}.
              A linked Instagram account connects together with its Page.
            </p>
            <label className="block text-sm">
              Search found Pages
              <input className="field mt-1 min-h-11" type="search" value={query}
                placeholder="Page name, Page ID or Instagram handle"
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Escape") setQuery(""); }} />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className="action"
              disabled={connecting || allSelected}
              onClick={() => setSelected(new Set(pages.map((page) => page.page_id)))}
            >
              Select all
            </button>
            <button
              type="button"
              className="action"
              disabled={connecting || selected.size === 0}
              onClick={() => setSelected(new Set())}
            >
              Clear
            </button>
            <button
              type="button"
              className="action"
              disabled={connecting || !pages.some((pg) => !pg.already_connected)}
              onClick={() => setSelected(new Set(pages.filter((pg) => !pg.already_connected).map((pg) => pg.page_id)))}
            >
              Select new only
            </button>
            <span role="status" className="text-sm text-muted">{selected.size} of {pages.length} selected</span>
          </div>

          <fieldset className="space-y-2" disabled={connecting}>
            <legend className="sr-only">Facebook Pages to connect</legend>
            {pages
              .filter((page) => {
                const q = query.trim().toLowerCase();
                return !q || (page.page_name || "").toLowerCase().includes(q)
                  || page.page_id.includes(q)
                  || (page.instagram_username || "").toLowerCase().includes(q.replace(/^@/, ""));
              })
              .map((page) => {
              const checked = selected.has(page.page_id);
              return (
                <label
                  key={page.page_id}
                  className={`flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-lg border px-3 py-3 text-sm ${
                    checked ? "border-[color-mix(in_srgb,var(--success)_50%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)]" : "border-stroke"
                  }`}
                >
                  <input
                    type="checkbox"
                    className="h-5 w-5 shrink-0"
                    checked={checked}
                    onChange={(event) => {
                      const nextChecked = event.target.checked;
                      setSelected((current) => {
                        const next = new Set(current);
                        if (nextChecked) next.add(page.page_id);
                        else next.delete(page.page_id);
                        return next;
                      });
                    }}
                  />
                  <span className="min-w-0 flex-1 space-y-0.5">
                    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="min-w-0 break-words font-medium">{page.page_name || "Unnamed Page"}</span>
                      {page.already_connected ? (
                        <span className="shrink-0 rounded-full border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-2 py-0.5 text-xs font-medium text-success">
                          Already connected
                        </span>
                      ) : null}
                    </span>
                    <span className="block break-all text-xs text-muted-2">Page ID {page.page_id}</span>
                    {page.instagram_username ? (
                      <span className="block break-all text-sm text-foreground/75">Instagram @{page.instagram_username}</span>
                    ) : (
                      <span className="block text-sm text-muted">No Instagram linked</span>
                    )}
                  </span>
                </label>
              );
            })}
          </fieldset>

          {query && !pages.some((page) => (page.page_name || "").toLowerCase().includes(query.trim().toLowerCase()) || page.page_id.includes(query.trim()) || (page.instagram_username || "").toLowerCase().includes(query.trim().toLowerCase().replace(/^@/, ""))) ? (
            <p role="status" className="text-sm text-muted">No found Page matches “{query}”. Selection is unchanged.</p>
          ) : null}
          {connectError ? <p role="alert" className="break-words text-sm text-danger">{connectError}</p> : null}

          <button
            type="button"
            className="action action-primary w-full sm:w-auto"
            disabled={connecting || selected.size === 0}
            onClick={() => void connectSelected()}
          >
            {connecting
              ? "Connecting…"
              : allSelected && pages.length > 1
                ? `Connect all ${pages.length} Pages`
                : `Connect ${selected.size} ${selected.size === 1 ? "Page" : "Pages"}`}
          </button>
          {selected.size === 0 ? <p className="text-xs text-muted-2">Select at least one Page to connect.</p> : null}
        </div>
      ) : null}

      {phase === "success" ? (
        <div className="panel max-w-2xl space-y-5">
          <div className="space-y-2">
            <h2 className="break-words text-base font-medium">
              {connected.length ? `Connected ${connected.length} ${connected.length === 1 ? "Page" : "Pages"}` : "You're connected"}
            </h2>
            <p role="status" className="text-sm text-muted">
              {connected.length
                ? "These Facebook Pages — and their linked Instagram accounts — are ready to use."
                : "Your Pages are connected and ready to use."}
            </p>
          </div>
          {connected.length ? (
            <ul className="space-y-2">
              {connected.map((page) => (
                <li key={page.id} className="min-w-0 rounded-lg border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_6%,transparent)] px-3 py-3 text-sm">
                  <p className="break-words font-medium">{page.page_name || "Unnamed Page"}</p>
                  <p className="break-all text-xs text-muted-2">Page ID {page.page_id}</p>
                  {page.instagram_username ? (
                    <p className="break-all text-sm text-foreground/75">Instagram @{page.instagram_username}</p>
                  ) : (
                    <p className="text-sm text-muted">No Instagram linked</p>
                  )}
                </li>
              ))}
            </ul>
          ) : null}
          {skippedIds.length ? (
            <p role="alert" className="break-words text-sm text-warning">
              {skippedIds.length} selected Page{skippedIds.length === 1 ? "" : "s"} did not connect
              (ID{skippedIds.length === 1 ? "" : "s"} {skippedIds.join(", ")}) — Facebook gave no access
              token for {skippedIds.length === 1 ? "it" : "them"}. Start again to retry just those.
            </p>
          ) : null}
          <div className="space-y-2 text-sm text-muted">
            <h3 className="font-medium text-foreground">Next steps</h3>
            <ul className="list-disc space-y-1 pl-5">
              <li>On the Pages screen, set each Page&apos;s caption language and bulk Story / Instagram defaults.</li>
              <li>Create or check an agent for each Page — connecting alone publishes nothing.</li>
              <li>Pages without Instagram recorded need a professional Instagram account linked to the Page in Meta, then reconnect.</li>
            </ul>
          </div>
          {/* Wave 75: the journey's next step is creating something
              that posts — defaults can wait one click. */}
          <div className="flex flex-wrap gap-2">
            <Link href="/influencers/new" className="action action-primary w-full sm:w-auto">Create your first influencer</Link>
            <Link href="/pages" className="action w-full sm:w-auto">View connections &amp; set defaults</Link>
            <Link href="/agents" className="action w-full sm:w-auto">Check agents</Link>
            {skippedIds.length ? (
              <Link href="/pages/connect" className="action w-full sm:w-auto">Retry skipped Pages</Link>
            ) : (
              <Link href="/pages/connect" className="action w-full sm:w-auto">Connect more Pages</Link>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
