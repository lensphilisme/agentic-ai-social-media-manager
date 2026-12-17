"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { navigation } from "./navigation";

export function SideNav() {
  const pathname = usePathname();
  return (
    <aside className="sticky top-0 flex h-dvh flex-col overflow-y-auto border-r border-stroke bg-surface">
      <div className="px-5 pt-6 pb-4">
        <div className="font-serif text-lg">Agentic Panel</div>
        <p className="mt-2 text-sm text-muted">Content, schedules, comments, and growth.</p>
      </div>
      <nav aria-label="Main navigation" className="px-3 pb-6">
        <ul className="space-y-1">
          {navigation.map((item) => {
            const longest = navigation.filter((n) => pathname === n.href || pathname.startsWith(`${n.href}/`)).sort((a, b) => b.href.length - a.href.length)[0];
            const active = longest?.href === item.href;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-11 items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm ${
                    active
                      ? "bg-emerald-400/15 font-semibold text-foreground shadow-[inset_3px_0_0_#06d6a0]"
                      : "text-foreground/75 hover:bg-surface-2"
                  }`}
                >
                  <span>{item.label}</span>
                  <span className={`text-xs ${active ? "text-success" : "text-muted"}`}>{item.hint}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <p className="px-5 pb-5 text-xs text-muted">
        Press <kbd className="rounded border border-stroke-2 bg-inset-2 px-1 font-mono">?</kbd> for
        keyboard shortcuts (<kbd className="rounded border border-stroke-2 bg-inset-2 px-1 font-mono">g</kbd> then a letter).
      </p>
    </aside>
  );
}
