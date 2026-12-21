"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV_GROUPS, navMatch, type NavItem } from "./navigation";
import { useFavorites, useRecents } from "@/lib/nav-prefs";
import { useSheetDrag } from "./MobileKit";
import { groupLabel, localizedNavigation, localizedQuickActions, t } from "@/lib/i18n";
import { useLocale } from "./useLocale";

/**
 * Wave 13A mobile nav. Bottom bar (thumb reach): Dashboard, Studio,
 * Create, Comments, More. Create opens a one-tap quick-action sheet —
 * starting a post/agent/influencer used to cost More -> scan 21 rows
 * -> page -> find the button. The More drawer is now grouped with
 * Pinned/Recent first and a Search entry, matching the desktop
 * sidebar instead of one flat 21-row list.
 */
export function MobileNav() {
  const pathname = usePathname();
  const drawer = useRef<HTMLDialogElement>(null);
  const createSheet = useRef<HTMLDialogElement>(null);
  const moreTrigger = useRef<HTMLButtonElement>(null);
  const createTrigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  // Wave 26: drag the sheet handle down to dismiss (Close/Esc/backdrop
  // still work — the gesture is a shortcut, never the only way out).
  const createDrag = useSheetDrag(createSheet, () => closeCreate());
  const drawerDrag = useSheetDrag(drawer, () => closeDrawer());
  const [locale] = useLocale();
  const navItems = localizedNavigation(locale);
  const favorites = useFavorites();
  const recents = useRecents();
  const activeHref = navMatch(pathname)?.href;
  const byHref = new Map(navItems.map((n) => [n.href, n]));
  const pinned = favorites.map((h) => byHref.get(h)).filter((n): n is NavItem => Boolean(n));
  const recent = recents
    .filter((h) => h !== activeHref && !favorites.includes(h))
    .map((h) => byHref.get(h))
    .filter((n): n is NavItem => Boolean(n))
    .slice(0, 4);

  useEffect(() => {
    if (!open && !createOpen) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open, createOpen]);

  function closeDrawer(refocus = true) {
    drawer.current?.close();
    setOpen(false);
    if (refocus) moreTrigger.current?.focus();
  }
  function closeCreate(refocus = true) {
    createSheet.current?.close();
    setCreateOpen(false);
    if (refocus) createTrigger.current?.focus();
  }

  function drawerRow(item: NavItem, keyPrefix: string) {
    return (
      <Link
        key={`${keyPrefix}-${item.href}`}
        href={item.href}
        onClick={() => closeDrawer(false)}
        aria-current={activeHref === item.href ? "page" : undefined}
        className={`flex min-h-11 items-center justify-between gap-3 rounded-xl px-3 py-2 hover:bg-surface-2 ${
          activeHref === item.href ? "bg-[color-mix(in_srgb,var(--success)_13%,transparent)] font-semibold" : ""
        }`}
      >
        <span>{item.label}</span>
        <span className="text-xs text-muted-2">{item.hint}</span>
      </Link>
    );
  }

  const primary = ["/dashboard", "/studio"] as const;
  const primaryAfter = ["/comments"] as const;
  const bottomLink = (href: string) => {
    const item = byHref.get(href)!;
    const active = activeHref === href;
    return (
      <Link key={href} href={href} aria-current={active ? "page" : undefined} className={active ? "active" : ""}>
        {item.label}
      </Link>
    );
  };

  return (
    <div className="md:hidden">
      {/* Wave 73: brand lives in the layout's sticky mobile bar now;
          a separate brand row cost 56px before content. */}
      <nav aria-label={t(locale, "mobileNav")} className="mobile-bottom-nav">
        {primary.map(bottomLink)}
        <button
          ref={createTrigger}
          type="button"
          aria-haspopup="dialog"
          aria-expanded={createOpen}
          aria-controls="mobile-create"
          onClick={() => {
            createSheet.current?.showModal();
            setCreateOpen(true);
          }}
          className="font-semibold"
        >
          <span aria-hidden="true" className="mr-0.5 text-base leading-none">+</span> {t(locale, "create")}
        </button>
        {primaryAfter.map(bottomLink)}
        <button
          ref={moreTrigger}
          type="button"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-controls="mobile-navigation"
          onClick={() => {
            drawer.current?.showModal();
            setOpen(true);
          }}
        >
          {t(locale, "more")}
        </button>
      </nav>

      <dialog
        ref={createSheet}
        id="mobile-create"
        aria-labelledby="create-title"
        className="mobile-drawer"
        onCancel={() => closeCreate()}
        onClose={() => setCreateOpen(false)}
        onClick={(e) => {
          if (e.target === createSheet.current) closeCreate();
        }}
      >
        <div className="sheet-handle" aria-hidden="true" {...createDrag} />
        <div className="flex items-center justify-between gap-3 border-b border-stroke pb-3">
          <h2 id="create-title" className="text-lg font-semibold">{t(locale, "create")}</h2>
          <button type="button" onClick={() => closeCreate()} aria-label={t(locale, "closeCreateMenu")} className="min-h-11 px-2">
            {t(locale, "close")}
          </button>
        </div>
        <nav aria-label={t(locale, "quickActions")} className="mt-3 grid gap-1">
          {localizedQuickActions(locale).map((action) => (
            <Link
              key={action.href + action.label}
              href={action.href}
              onClick={() => closeCreate(false)}
              className="flex min-h-11 items-center justify-between gap-3 rounded-xl px-3 py-2 hover:bg-surface-2"
            >
              <span className="font-medium">{action.label}</span>
              <span className="text-xs text-muted-2">{action.hint}</span>
            </Link>
          ))}
        </nav>
        <button
          type="button"
          onClick={() => {
            closeCreate(false);
            window.setTimeout(() => window.dispatchEvent(new Event("agentic:capture-idea")), 50);
          }}
          className="mt-1 flex min-h-11 w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left hover:bg-surface-2"
        >
          <span className="font-medium">+ Idea</span>
          <span className="text-xs text-muted-2">Capture a note or link</span>
        </button>
      </dialog>

      <dialog
        ref={drawer}
        id="mobile-navigation"
        aria-labelledby="navigation-title"
        className="mobile-drawer"
        onCancel={() => closeDrawer()}
        onClose={() => setOpen(false)}
        onClick={(e) => {
          if (e.target === drawer.current) closeDrawer();
        }}
      >
        <div className="sheet-handle" aria-hidden="true" {...drawerDrag} />
        <div className="flex items-center justify-between gap-3 border-b border-stroke pb-3">
          <h2 id="navigation-title" className="text-lg font-semibold">{t(locale, "navigate")}</h2>
          <button type="button" onClick={() => closeDrawer()} aria-label={t(locale, "closeNavigation")} className="min-h-11 px-2">
            {t(locale, "close")}
          </button>
        </div>
        <button
          type="button"
          className="action mt-3 min-h-11 w-full"
          onClick={() => {
            closeDrawer(false);
            window.setTimeout(() => window.dispatchEvent(new Event("agentic:open-search")), 50);
          }}
        >
          {t(locale, "searchEverything")}
        </button>
        <nav aria-label={t(locale, "allDestinations")} className="mt-2 grid gap-1">
          {pinned.length ? (
            <>
              <h3 className="px-3 pt-3 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{t(locale, "pinned")}</h3>
              {pinned.map((item) => drawerRow(item, "pin"))}
            </>
          ) : null}
          {recent.length ? (
            <>
              <h3 className="px-3 pt-3 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{t(locale, "recent")}</h3>
              {recent.map((item) => drawerRow(item, "recent"))}
            </>
          ) : null}
          {NAV_GROUPS.map((group) => (
            <div key={group} className="grid gap-1">
              <h3 className="px-3 pt-3 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{groupLabel(locale, group)}</h3>
              {navItems.filter((n) => n.group === group).map((item) => drawerRow(item, "nav"))}
            </div>
          ))}
        </nav>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-stroke pt-2">
          <button
            type="button"
            className="flex min-h-11 items-center rounded-xl px-3 py-2 font-medium hover:bg-surface-2"
            onClick={() => {
              closeDrawer(false);
              window.setTimeout(() => window.dispatchEvent(new Event("agentic:open-help")), 50);
            }}
          >
            {t(locale, "help")}
          </button>
          <button
            type="button"
            className="flex min-h-11 items-center rounded-xl px-3 py-2 font-medium hover:bg-surface-2"
            onClick={() => {
              closeDrawer(false);
              window.dispatchEvent(new Event("agentic:sign-out"));
            }}
          >
            {t(locale, "signOut")}
          </button>
        </div>
      </dialog>
    </div>
  );
}
