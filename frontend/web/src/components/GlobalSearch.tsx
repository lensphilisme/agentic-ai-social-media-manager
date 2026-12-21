"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiGetJson } from "@/lib/api";
import {
  SEARCH_GROUP_LABELS,
  type SearchResponse,
} from "@/lib/wave4";
import { navigation } from "./navigation";
import { localizedNavigation, localizedQuickActions, t } from "@/lib/i18n";
import { useLocale } from "./useLocale";
import { recordRecent, useFavorites, useRecents } from "@/lib/nav-prefs";

type Entry = { key: string; title: string; subtitle: string; href: string; match?: string };
type Section = { label: string; entries: Entry[] };

/**
 * Cmd/Ctrl+K (plus a visible Search button for touch, and the
 * "agentic:open-search" event from the sidebar / mobile drawer /
 * "/" shortcut). Wave 13A: the empty state is no longer dead space —
 * quick actions, pinned and recent destinations, and every page are
 * one Enter away before typing; typing filters actions/destinations
 * locally from the first character, merged above the owner-scoped
 * API results (agents, Pages, posts, topics, templates, comments).
 * Arrow keys move, Enter opens, Esc closes.
 */

export function GlobalSearch({ initialOpen = false }: { initialOpen?: boolean } = {}) {
  const [locale] = useLocale();
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [active, setActive] = useState(0);
  const requestSeq = useRef(0);
  // Wave 46: per-query result cache (backspace/reopen is instant, no
  // refetch) capped so a long session cannot grow it without bound.
  const resultCache = useRef(new Map<string, SearchResponse>());
  const favorites = useFavorites();
  const recents = useRecents();

  const sections = useMemo<Section[]>(() => {
    const q = query.trim().toLowerCase();
    // Wave 55: labels follow UI language; English label/hint ride
    // along in `match` so typing English still finds things in ES/HT.
    const localNav = localizedNavigation(locale);
    const byHref = new Map(localNav.map((n) => [n.href, n]));
    const englishByHref = new Map(navigation.map((n) => [n.href, n]));
    const dest = (href: string): Entry | null => {
      const item = byHref.get(href);
      const en = englishByHref.get(href);
      return item ? { key: `dest-${href}`, title: item.label, subtitle: item.hint, href, match: en ? `${en.label} ${en.hint}` : "" } : null;
    };
    const actions: Entry[] = localizedQuickActions(locale).map((a) => ({
      key: `action-${a.id}`,
      title: a.label,
      subtitle: a.hint,
      href: a.href,
      match: a.id.replace(/-/g, " "),
    }));
    const matches = (e: Entry) =>
      !q || e.title.toLowerCase().includes(q) || e.subtitle.toLowerCase().includes(q) ||
      (e.match ?? "").toLowerCase().includes(q);

    const out: Section[] = [];
    if (!q) {
      out.push({ label: t(locale, "quickActions"), entries: actions });
      const pinned = favorites.map(dest).filter((e): e is Entry => Boolean(e));
      if (pinned.length) out.push({ label: t(locale, "pinned"), entries: pinned });
      const recent = recents
        .filter((h) => !favorites.includes(h))
        .map(dest)
        .filter((e): e is Entry => Boolean(e))
        .slice(0, 5);
      if (recent.length) out.push({ label: t(locale, "recent"), entries: recent });
      out.push({
        label: t(locale, "goTo"),
        entries: localNav.map((n) => dest(n.href)!).filter(Boolean),
      });
      return out;
    }
    const actionHits = actions.filter(matches);
    if (actionHits.length) out.push({ label: t(locale, "quickActions"), entries: actionHits });
    const destHits = localNav
      .map((n) => dest(n.href)!)
      .filter((e) => matches(e) || e.href.slice(1).includes(q));
    if (destHits.length) out.push({ label: t(locale, "goTo"), entries: destHits });
    // Wave 46: never merge the previous query's API groups under a
    // new query while its fetch is still in flight.
    if (result && result.query.toLowerCase() === q.replace(/\s+/g, " ")) {
      const groupLabel = (key: string, fallback: string) =>
        key === "posts" ? t(locale, "posts")
        : byHref.get(`/${key}`)?.label ?? fallback;
      for (const [key, label] of SEARCH_GROUP_LABELS) {
        const items = result.groups[key] ?? [];
        if (items.length) {
          out.push({
            label: groupLabel(key, label),
            entries: items.map((item) => ({
              key: `${item.type}-${item.id}`,
              title: item.title,
              subtitle: item.subtitle,
              href: item.href,
            })),
          });
        }
      }
    }
    return out;
  }, [query, result, favorites, recents, locale]);

  const flat = useMemo(() => sections.flatMap((s) => s.entries), [sections]);

  const close = useCallback(() => {
    dialogRef.current?.close();
    setOpen(false);
    // Return focus to the Search button (also when opened via Ctrl+K
    // from elsewhere, where there is no other sensible landing spot).
    triggerRef.current?.focus();
  }, []);

  const show = useCallback(() => {
    setOpen(true);
    setActive(0);
    if (dialogRef.current) delete dialogRef.current.dataset.navigating;
    requestAnimationFrame(() => {
      if (dialogRef.current && !dialogRef.current.open) {
        dialogRef.current.showModal();
      }
      inputRef.current?.focus();
      inputRef.current?.select();
    });
  }, []);

  // Wave 21: mounted lazily by DeferredChrome; when the mount was
  // triggered by a Search click / Cmd+K, open immediately.
  const openedOnce = useRef(false);
  useEffect(() => {
    if (initialOpen && !openedOnce.current) {
      openedOnce.current = true;
      show();
    }
  }, [initialOpen, show]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (dialogRef.current?.open) close();
        else show();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("agentic:open-search", show);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("agentic:open-search", show);
    };
  }, [close, show]);

  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2) return;
    const cached = resultCache.current.get(q);
    if (cached) {
      requestSeq.current += 1;
      setResult(cached);
      setError("");
      setLoading(false);
      return;
    }
    const seq = ++requestSeq.current;
    // Wave 46: abort the superseded fetch instead of letting every
    // keystroke's request run to completion on the server.
    const controller = new AbortController();
    const timer = setTimeout(() => {
      apiGetJson<SearchResponse>(
        `/search?q=${encodeURIComponent(q)}&limit_per_group=6`,
        { signal: controller.signal },
      )
        .then((data) => {
          const cache = resultCache.current;
          cache.set(q, data);
          if (cache.size > 30) cache.delete(cache.keys().next().value as string);
          if (requestSeq.current !== seq) return;
          setResult(data);
          setError("");
        })
        .catch((e: unknown) => {
          if (requestSeq.current !== seq) return;
          if (e instanceof Error && e.name === "AbortError") return;
          setError(e instanceof Error ? e.message : t(locale, "searchFailed"));
          setResult(null);
        })
        .finally(() => {
          if (requestSeq.current === seq) setLoading(false);
        });
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, query, locale]);

  useEffect(() => {
    listRef.current
      ?.querySelector(`[data-search-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function choose(item: Entry | undefined) {
    if (!item) return;
    if (navigation.some((n) => n.href === item.href)) recordRecent(item.href);
    if (dialogRef.current) dialogRef.current.dataset.navigating = "1";
    dialogRef.current?.close();
    setOpen(false);
    setQuery("");
    router.push(item.href);
  }

  function onInputKeyDown(event: React.KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((a) => Math.min(a + 1, Math.max(flat.length - 1, 0)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (event.key === "Home") {
      event.preventDefault();
      setActive(0);
    } else if (event.key === "End") {
      event.preventDefault();
      setActive(Math.max(flat.length - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(flat[active]);
    } else if (event.key === "Escape") {
      // type="search" swallows Esc to clear the field in Chrome, so the
      // native dialog cancel never fires — close explicitly.
      event.preventDefault();
      close();
    }
  }

  const q = query.trim();
  let index = -1;
  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="action min-h-11"
        onClick={show}
        aria-haspopup="dialog"
        aria-label={t(locale, "searchEverythingAria")}
        aria-keyshortcuts="Control+K Meta+K"
      >
        <svg aria-hidden="true" viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0 md:hidden" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
        <span className="hidden md:inline">{t(locale, "search")}</span>
        <kbd className="hidden rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs lg:inline">
          Ctrl K
        </kbd>
      </button>
      <dialog
        ref={dialogRef}
        aria-labelledby="global-search-title"
        className="mx-auto mt-[8dvh] w-[min(94vw,38rem)] rounded-2xl border border-stroke bg-popover p-0 text-foreground shadow-2xl backdrop:bg-[var(--overlay)]"
        onClose={() => { setOpen(false); if (!dialogRef.current?.dataset.navigating) triggerRef.current?.focus(); }}
        onClick={(e) => {
          if (e.target === dialogRef.current) close();
        }}
      >
        <div className="flex max-h-[85dvh] flex-col">
          <div className="border-b border-stroke p-4 pb-3">
            <h2 id="global-search-title" className="sr-only">
              {t(locale, "searchDialogTitle")}
            </h2>
            <input
              ref={inputRef}
              type="search"
              value={query}
              onChange={(e) => {
                const value = e.target.value;
                setQuery(value);
                setActive(0);
                if (value.trim().length < 2) {
                  requestSeq.current += 1;
                  setResult(null);
                  setLoading(false);
                  setError("");
                } else {
                  setLoading(true);
                }
              }}
              onKeyDown={onInputKeyDown}
              placeholder={t(locale, "searchPlaceholder")}
              aria-label={t(locale, "search")}
              aria-expanded={flat.length > 0}
              aria-activedescendant={
                flat[active] ? `global-search-option-${active}` : undefined
              }
              role="combobox"
              aria-autocomplete="list"
              aria-controls="global-search-results"
              autoComplete="off"
              className="min-h-11 w-full rounded-xl border border-stroke bg-surface px-3 py-2 text-base text-foreground outline-none focus:border-stroke-2"
            />
            <p className="mt-2 text-xs text-muted" aria-live="polite">
              {loading
                ? t(locale, "searching")
                : q.length < 2
                  ? t(locale, "searchHint")
                  : result
                    ? t(locale, "searchResultCount", { count: String(flat.length) })
                    : ""}
            </p>
            {error ? (
              <p role="alert" className="mt-2 text-sm text-danger">
                {error}
              </p>
            ) : null}
          </div>
          <div
            ref={listRef}
            id="global-search-results"
            role="listbox"
            tabIndex={-1}
            aria-label={t(locale, "searchResults")}
            className="min-h-0 overflow-y-auto p-2"
          >
            {q.length >= 2 && result && flat.length === 0 && !loading ? (
              <p className="px-3 py-6 text-center text-sm text-muted">
                {t(locale, "searchNoMatch", { query: result.query })}
              </p>
            ) : null}
            {sections.map((section) => (
              <div key={section.label} role="group" aria-labelledby={`global-search-group-${section.label.replace(/\W+/g, "-")}`} className="mb-2">
                <h3 id={`global-search-group-${section.label.replace(/\W+/g, "-")}`} className="px-3 pt-2 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">
                  {section.label}
                </h3>
                <ul role="none">
                  {section.entries.map((item) => {
                    index += 1;
                    const i = index;
                    return (
                      <li key={item.key} role="none">
                        <button
                          type="button"
                          id={`global-search-option-${i}`}
                          data-search-index={i}
                          role="option"
                          tabIndex={-1}
                          aria-selected={i === active}
                          onMouseEnter={() => setActive(i)}
                          onClick={() => choose(item)}
                          className={`flex min-h-11 w-full flex-col items-start gap-0.5 rounded-xl px-3 py-2 text-left ${
                            i === active ? "bg-surface-2" : ""
                          }`}
                        >
                          <span className="w-full truncate text-sm font-medium">
                            {item.title}
                          </span>
                          <span className="w-full truncate text-xs text-muted">
                            {item.subtitle}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </div>
      </dialog>
    </>
  );
}
