"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiGetJson } from "@/lib/api";
import {
  SEARCH_GROUP_LABELS,
  type SearchItem,
  type SearchResponse,
} from "@/lib/wave4";

/**
 * Wave 4 global search: Cmd/Ctrl+K anywhere in the panel (plus a
 * visible Search button for touch), grouped owner-scoped results
 * across agents, Pages, posts, topics, templates and comments.
 * Arrow keys move, Enter opens, Esc closes.
 */
export function GlobalSearch() {
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [active, setActive] = useState(0);
  const requestSeq = useRef(0);

  const flat = useMemo<SearchItem[]>(
    () =>
      result
        ? SEARCH_GROUP_LABELS.flatMap(([key]) => result.groups[key] ?? [])
        : [],
    [result],
  );

  const close = useCallback(() => {
    dialogRef.current?.close();
    setOpen(false);
  }, []);

  const show = useCallback(() => {
    setOpen(true);
    requestAnimationFrame(() => {
      if (dialogRef.current && !dialogRef.current.open) {
        dialogRef.current.showModal();
      }
      inputRef.current?.focus();
      inputRef.current?.select();
    });
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (dialogRef.current?.open) close();
        else show();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [close, show]);

  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2) return;
    const seq = ++requestSeq.current;
    const timer = setTimeout(() => {
      apiGetJson<SearchResponse>(
        `/search?q=${encodeURIComponent(q)}&limit_per_group=6`,
      )
        .then((data) => {
          if (requestSeq.current !== seq) return;
          setResult(data);
          setActive(0);
          setError("");
        })
        .catch((e: unknown) => {
          if (requestSeq.current !== seq) return;
          setError(e instanceof Error ? e.message : "Search failed. Try again.");
          setResult(null);
        })
        .finally(() => {
          if (requestSeq.current === seq) setLoading(false);
        });
    }, 200);
    return () => clearTimeout(timer);
  }, [open, query]);

  useEffect(() => {
    listRef.current
      ?.querySelector(`[data-search-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function choose(item: SearchItem | undefined) {
    if (!item) return;
    close();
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
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(flat[active]);
    }
  }

  let index = -1;
  return (
    <>
      <button
        type="button"
        className="action min-h-11"
        onClick={show}
        aria-haspopup="dialog"
        aria-label="Search everything (Control or Command K)"
      >
        Search
        <kbd className="hidden rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs sm:inline">
          Ctrl K
        </kbd>
      </button>
      <dialog
        ref={dialogRef}
        aria-labelledby="global-search-title"
        className="w-[min(94vw,38rem)] rounded-2xl border border-stroke bg-popover p-0 text-foreground shadow-2xl backdrop:bg-black/60"
        onClose={() => setOpen(false)}
        onClick={(e) => {
          if (e.target === dialogRef.current) close();
        }}
      >
        <div className="flex max-h-[85dvh] flex-col">
          <div className="border-b border-stroke p-4 pb-3">
            <h2 id="global-search-title" className="sr-only">
              Search agents, Pages, posts, topics, templates and comments
            </h2>
            <input
              ref={inputRef}
              type="search"
              value={query}
              onChange={(e) => {
                const value = e.target.value;
                setQuery(value);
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
              placeholder="Search agents, Pages, posts, topics, templates, comments…"
              aria-label="Search"
              aria-expanded={flat.length > 0}
              aria-activedescendant={
                flat[active] ? `global-search-option-${active}` : undefined
              }
              role="combobox"
              aria-controls="global-search-results"
              autoComplete="off"
              className="min-h-11 w-full rounded-xl border border-stroke bg-surface px-3 py-2 text-base text-foreground outline-none focus:border-stroke-2"
            />
            <p className="mt-2 text-xs text-muted" aria-live="polite">
              {loading
                ? "Searching…"
                : query.trim().length < 2
                  ? "Type at least 2 characters. ↑↓ to move, Enter to open, Esc to close."
                  : result
                    ? `${result.total} result${result.total === 1 ? "" : "s"}`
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
            aria-label="Search results"
            className="min-h-0 overflow-y-auto p-2"
          >
            {result && result.total === 0 && !loading ? (
              <p className="px-3 py-6 text-center text-sm text-muted">
                Nothing found for “{result.query}”.
              </p>
            ) : null}
            {result
              ? SEARCH_GROUP_LABELS.map(([key, label]) => {
                  const items = result.groups[key] ?? [];
                  if (!items.length) return null;
                  return (
                    <section key={key} aria-label={label} className="mb-2">
                      <h3 className="px-3 pt-2 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">
                        {label}
                      </h3>
                      <ul>
                        {items.map((item) => {
                          index += 1;
                          const i = index;
                          return (
                            <li key={`${item.type}-${item.id}`}>
                              <button
                                type="button"
                                id={`global-search-option-${i}`}
                                data-search-index={i}
                                role="option"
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
                    </section>
                  );
                })
              : null}
          </div>
        </div>
      </dialog>
    </>
  );
}
