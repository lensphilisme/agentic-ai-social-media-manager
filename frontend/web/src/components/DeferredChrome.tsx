"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import { SHORTCUTS } from "@/lib/shortcuts";

/**
 * Wave 21 deferred panel chrome.
 *
 * GlobalSearch + KeyboardShortcuts + PwaManager used to ride in the
 * layout chunk of EVERY panel route (~51kB raw shared chunk) even
 * though search/shortcuts are used on a fraction of visits and the
 * PWA registration is pure background work. Now:
 * - The Search button paints immediately as a same-size placeholder;
 *   the real dialog chunk loads on hover/focus/click, Cmd/Ctrl+K,
 *   "/", or the sidebar's "agentic:open-search" event, and opens
 *   straight away when the trigger was an open intent.
 * - Shortcuts + PWA mount on idle (requestIdleCallback, 2s cap), so
 *   first paint/hydration never competes with them. The search chunk
 *   is also warmed on idle so the first Cmd+K is instant.
 * - On idle (and only when the connection is not metered/slow), the
 *   likely next routes are prefetched so nav clicks paint instantly.
 *   Save-Data and 2g connections skip prefetch entirely.
 */
const GlobalSearch = dynamic(
  () => import("./GlobalSearch").then((m) => m.GlobalSearch),
  { ssr: false },
);
const KeyboardShortcuts = dynamic(
  () => import("./KeyboardShortcuts").then((m) => m.KeyboardShortcuts),
  { ssr: false },
);
const QuickIdeaCapture = dynamic(
  () => import("./QuickIdeaCapture").then((m) => m.QuickIdeaCapture),
  { ssr: false },
);
// Wave 76: session-expired banner (mid-work 401) — async chunk, it
// only matters after an expiry and must not ride in every panel
// route's sync JS.
const SessionExpiredBanner = dynamic(
  () => import("./SessionExpiredBanner").then((m) => m.SessionExpiredBanner),
  { ssr: false },
);
const PwaManager = dynamic(
  () => import("./PwaManager").then((m) => m.PwaManager),
  { ssr: false },
);

const PREFETCH_ROUTES = ["/dashboard", "/studio", "/comments", "/scheduler", "/templates"];

function connectionAllowsPrefetch(): boolean {
  const nav = navigator as Navigator & {
    connection?: { saveData?: boolean; effectiveType?: string };
  };
  const conn = nav.connection;
  if (!conn) return true;
  if (conn.saveData) return false;
  return conn.effectiveType !== "slow-2g" && conn.effectiveType !== "2g";
}

function onIdle(callback: () => void): () => void {
  if (typeof window.requestIdleCallback === "function") {
    const id = window.requestIdleCallback(callback, { timeout: 2000 });
    return () => window.cancelIdleCallback(id);
  }
  const id = window.setTimeout(callback, 800);
  return () => window.clearTimeout(id);
}

export function DeferredChrome() {
  const router = useRouter();
  const pathname = usePathname();
  const [searchMounted, setSearchMounted] = useState(false);
  const [searchOpenOnMount, setSearchOpenOnMount] = useState(false);
  const [idleMounted, setIdleMounted] = useState(false);
  const [shortcutsLive, setShortcutsLive] = useState(false);
  const searchMountedRef = useRef(false);
  const pendingGRef = useRef(0);

  const mountSearch = useCallback((open: boolean) => {
    if (open) setSearchOpenOnMount(true);
    if (!searchMountedRef.current) {
      searchMountedRef.current = true;
      setSearchMounted(true);
    } else if (open) {
      // Already mounted: the real component owns the open event.
      window.dispatchEvent(new Event("agentic:open-search"));
    }
  }, []);

  // Open intents that arrive before the chunk loads.
  useEffect(() => {
    if (searchMounted) return;
    // Wave 73: a click landing while the search chunk is still
    // loading re-dispatched agentic:open-search from mountSearch
    // into this very listener — infinite recursion (RangeError).
    // During the mount window just record the open intent; the
    // GlobalSearch initialOpen effect honours it on arrival.
    const onOpenEvent = () => {
      if (searchMountedRef.current) setSearchOpenOnMount(true);
      else mountSearch(true);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing =
        target instanceof HTMLElement &&
        (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        mountSearch(true);
      } else if (event.key === "/" && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey && !typing) {
        event.preventDefault();
        mountSearch(true);
      }
    };
    window.addEventListener("agentic:open-search", onOpenEvent);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("agentic:open-search", onOpenEvent);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [searchMounted, mountSearch]);

  // Wave 56: shortcuts live from first paint. The full
  // KeyboardShortcuts chunk (HelpCenter included) still idle-mounts
  // for perf; until it signals live, this handler — same guards,
  // same SHORTCUTS table — answers `n`, g-keys and `?` (which mounts
  // the chunk immediately and opens help on arrival). defaultPrevented
  // makes the brief both-listeners handoff single-fire.
  useEffect(() => {
    if (shortcutsLive) return;
    const onLive = () => setShortcutsLive(true);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target instanceof HTMLElement &&
          (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))) return;
      if (document.querySelector("dialog[open]")) return;
      const key = event.key.toLowerCase();
      if (key === "?" || (event.key === "/" && event.shiftKey)) {
        event.preventDefault();
        (window as unknown as { __agenticOpenHelp?: boolean }).__agenticOpenHelp = true;
        setIdleMounted(true);
        return;
      }
      if (key === "escape") { pendingGRef.current = 0; return; }
      const now = Date.now();
      if (pendingGRef.current && now - pendingGRef.current <= 1000) {
        pendingGRef.current = 0;
        const match = SHORTCUTS.find((shortcut) => shortcut.keys === `g ${key}`);
        if (match) { event.preventDefault(); router.push(match.href); }
        return;
      }
      if (key === "g" && !event.shiftKey) { pendingGRef.current = now; return; }
      if (key === "n" && !event.shiftKey) {
        event.preventDefault();
        router.push("/studio?tab=manual");
      }
    };
    window.addEventListener("agentic:shortcuts-live", onLive);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("agentic:shortcuts-live", onLive);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [router, shortcutsLive]);

  // Idle: mount shortcuts/PWA, warm the search chunk, prefetch routes.
  useEffect(() => {
    return onIdle(() => {
      setIdleMounted(true);
      void import("./GlobalSearch").catch(() => { /* retried on intent */ });
      if (connectionAllowsPrefetch()) {
        for (const route of PREFETCH_ROUTES) {
          if (route !== pathname) router.prefetch(route);
        }
      }
    });
    // Prefetch once per panel mount; pathname is read at idle time.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  return (
    <>
      <SessionExpiredBanner />
      {idleMounted ? (
        <>
          <KeyboardShortcuts />
          <PwaManager />
          <QuickIdeaCapture />
        </>
      ) : null}
      {searchMounted ? (
        <GlobalSearch initialOpen={searchOpenOnMount} />
      ) : (
        <button
          type="button"
          className="action min-h-11"
          onClick={() => mountSearch(true)}
          onMouseEnter={() => mountSearch(false)}
          aria-haspopup="dialog"
          aria-label="Search everything (Control or Command K)"
          aria-keyshortcuts="Control+K Meta+K"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0 md:hidden" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <span className="hidden md:inline">Search</span>
          <kbd className="hidden rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs lg:inline">
            Ctrl K
          </kbd>
        </button>
      )}
    </>
  );
}
