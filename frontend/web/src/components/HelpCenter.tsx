"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { localizedNavigation, t, type MessageKey } from "@/lib/i18n";
import { useLocale } from "./useLocale";
import {
  HELP_TOPICS,
  helpTopic,
  searchHelp,
  takePendingHelpTopic,
  type HelpTopic,
} from "@/lib/help-content";

const CATEGORIES = ["All", "Start", "Create", "Run", "Fix a problem", "Account"] as const;

/** Wave 55: category values stay English (they filter help-content);
 *  only the chip/badge label localizes. Topic bodies stay English. */
const CATEGORY_KEYS: Record<(typeof CATEGORIES)[number], MessageKey> = {
  All: "catAll", Start: "catStart", Create: "create", Run: "catRun",
  "Fix a problem": "catFix", Account: "catAccount",
};

/**
 * Wave 23 Help Center: searchable in-app help (press `?`, or any
 * HelpTip / "Get help" button via the agentic:open-help event).
 * Before this the only in-app help was the shortcuts list — answers
 * about held posts, Instagram retries, quota, clone, autosave/undo
 * lived only in repo docs the user never sees.
 *
 * Search is instant/local (lib/help-content), ↑↓+Enter picks a
 * result, Esc closes. The full shortcut table rides along at the
 * bottom so `?` keeps answering "what are the keys?" too.
 */
export function HelpCenter({
  shortcuts,
}: {
  shortcuts: { keys: string; label: string; href: string }[];
}) {
  const [locale] = useLocale();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>("All");
  const [selected, setSelected] = useState<HelpTopic | null>(null);
  const [highlight, setHighlight] = useState(0);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const backRef = useRef<HTMLButtonElement>(null);

  const results = useMemo(() => {
    const found = searchHelp(query);
    return category === "All" ? found : found.filter((t) => t.category === category);
  }, [query, category]);

  // Wave 55: shortcut rows localize by destination href (nav copy),
  // with the two non-nav rows keyed explicitly; English fallback kept.
  const shortcutLabel = (s: { keys: string; label: string; href: string }) => {
    if (s.href === "/studio?tab=manual") return t(locale, "createPostManual");
    if (s.href === "/team") return t(locale, "teamInvites");
    return localizedNavigation(locale).find((n) => n.href === s.href)?.label ?? s.label;
  };

  useEffect(() => {
    function show(topicId?: string) {
      const topic = helpTopic(topicId ?? takePendingHelpTopic());
      setSelected(topic ?? null);
      setQuery("");
      setCategory("All");
      setHighlight(0);
      setOpen(true);
    }
    function onEvent(event: Event) {
      show((event as CustomEvent<{ topic?: string }>).detail?.topic);
    }
    window.addEventListener("agentic:open-help", onEvent);
    // A HelpTip clicked before this lazy chunk mounted stashed a topic.
    const pending = takePendingHelpTopic();
    if (pending) show(pending);
    return () => window.removeEventListener("agentic:open-help", onEvent);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
      searchRef.current?.focus();
    }
    if (!open && dialog.open) dialog.close();
  }, [open ]);

  function selectTopic(topic: HelpTopic) {
    setSelected(topic);
    window.requestAnimationFrame(() => backRef.current?.focus());
  }

  function onSearchKey(event: React.KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setHighlight((h) => Math.min(h + 1, results.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlight((h) => Math.max(h - 1, 0));
    } else if (event.key === "Home") {
      event.preventDefault();
      setHighlight(0);
    } else if (event.key === "End") {
      event.preventDefault();
      setHighlight(Math.max(0, results.length - 1));
    } else if (event.key === "Enter" && results[highlight]) {
      event.preventDefault();
      selectTopic(results[highlight]);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="help-center-title"
      className="m-auto w-[min(94vw,42rem)] rounded-2xl border border-stroke bg-popover p-0 text-foreground shadow-2xl backdrop:bg-[var(--overlay)]"
      onClose={() => setOpen(false)}
      onKeyDown={(e) => {
        // Esc inside type=search only clears the text in Chromium and
        // never reaches the dialog cancel — close explicitly.
        if (e.key === "Escape") { e.preventDefault(); setOpen(false); }
      }}
      onClick={(e) => { if (e.target === dialogRef.current) setOpen(false); }}
    >
      <div className="max-h-[88dvh] overflow-y-auto p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="help-center-title" className="text-lg font-semibold">{t(locale, "help")}</h2>
            <p className="mt-1 text-sm text-muted">{t(locale, "helpIntro")}</p>
          </div>
          <button type="button" className="action min-h-11 shrink-0" onClick={() => setOpen(false)}>
            {t(locale, "close")}
          </button>
        </div>

        <label className="mt-4 block">
          <span className="sr-only">{t(locale, "helpSearch")}</span>
          <input
            ref={searchRef}
            type="search"
            value={query}
            onChange={(e) => { setQuery(e.target.value); setHighlight(0); setSelected(null); }}
            onKeyDown={onSearchKey}
            placeholder={t(locale, "helpSearchPlaceholder")}
            aria-controls={selected ? undefined : "help-results"}
            className="min-h-11 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-base text-foreground placeholder:text-muted-2"
          />
        </label>

        <p className="sr-only" aria-live="polite">
          {selected
            ? t(locale, "helpShowing", { title: selected.title })
            : `${t(locale, "helpTopicCount", { count: String(results.length) })}${results[highlight] ? ` ${t(locale, "helpHighlighted", { title: results[highlight].title })}` : ""}`}
        </p>

        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={t(locale, "helpCategories")}>
          {CATEGORIES.map((c) => (
            <button
              key={c}
              type="button"
              aria-pressed={category === c}
              onClick={() => { setCategory(c); setHighlight(0); }}
              className={`min-h-11 rounded-full border px-3 py-1 text-sm ${category === c ? "border-stroke-2 bg-surface-2 font-medium" : "border-stroke text-muted hover:bg-surface-2"}`}
            >
              {t(locale, CATEGORY_KEYS[c])}
            </button>
          ))}
        </div>

        {selected ? (
          <article aria-label={selected.title} className="mt-4 rounded-xl border border-stroke bg-inset p-4">
            <button ref={backRef} type="button" className="action min-h-11" onClick={() => { setSelected(null); window.requestAnimationFrame(() => searchRef.current?.focus()); }}>
              ← {t(locale, "allHelp")}
            </button>
            <h3 className="mt-3 text-base font-semibold">{selected.title}</h3>
            <p className="mt-1 text-sm text-muted">{selected.summary}</p>
            <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm">
              {selected.steps.map((step) => <li key={step}>{step}</li>)}
            </ol>
            {selected.href ? (
              <Link
                href={selected.href}
                className="action action-primary mt-4 inline-flex min-h-11 items-center"
                onClick={() => setOpen(false)}
              >
                {selected.hrefLabel ?? t(locale, "open")}
              </Link>
            ) : null}
          </article>
        ) : (
          <ul id="help-results" className="mt-4 space-y-1" aria-label={t(locale, "helpTopics")}>
            {results.length === 0 ? (
              <li className="rounded-xl border border-dashed border-stroke-2 p-4 text-sm text-muted">
                {t(locale, "helpNoMatch", { query })} <button type="button" className="underline underline-offset-2" onClick={() => setQuery("instagram")}>instagram</button>,{" "}
                <button type="button" className="underline underline-offset-2" onClick={() => setQuery("held")}>held</button>,{" "}
                <button type="button" className="underline underline-offset-2" onClick={() => setQuery("quota")}>quota</button> — {t(locale, "helpNoMatchHint", { count: String(HELP_TOPICS.length) })}
              </li>
            ) : results.map((topic, index) => (
              <li key={topic.id}>
                <button
                  type="button"
                  onMouseEnter={() => setHighlight(index)}
                  onClick={() => selectTopic(topic)}
                  className={`flex min-h-11 w-full flex-col items-start gap-0.5 rounded-xl px-3 py-2 text-left ${index === highlight ? "bg-surface-2" : "hover:bg-surface-2"}`}
                >
                  <span className="flex flex-wrap items-center gap-2 text-sm font-medium">
                    {topic.title}
                    <span className="rounded-full border border-stroke px-2 py-0.5 text-[11px] font-normal text-muted">{t(locale, CATEGORY_KEYS[topic.category as (typeof CATEGORIES)[number]] ?? "catAll")}</span>
                  </span>
                  <span className="text-sm text-muted">{topic.summary}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        <details className="mt-5 rounded-xl border border-stroke p-3">
          <summary className="min-h-11 cursor-pointer py-2 text-sm font-medium">
            {t(locale, "shortcutsTitle")}
          </summary>
          <p className="text-sm text-muted">{t(locale, "shortcutsIntro")}</p>
          <ul className="mt-2 grid grid-cols-1 gap-1 sm:grid-cols-2">
            {shortcuts.map((s) => (
              <li key={s.keys} className="flex min-h-11 items-center justify-between gap-3 rounded-lg px-2 py-1 text-sm hover:bg-surface-2">
                <span>{shortcutLabel(s)}</span>
                <span className="flex gap-1" aria-label={t(locale, "pressKeys", { keys: s.keys })}>
                  {s.keys.split(" ").map((k) => (
                    <kbd key={k} className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">{k}</kbd>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </dialog>
  );
}
