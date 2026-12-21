import dynamic from "next/dynamic";

// Wave 71: sidebar links paint from SSR and work before hydration;
// its chunk (favorites/recents/intent-prefetch) loads async instead
// of riding in every panel route's sync JS. MobileNav stays sync —
// its Create/More sheets are primary mobile actions.
const SideNav = dynamic(
  () => import("@/components/SideNav").then((m) => m.SideNav),
  { loading: () => <div aria-hidden="true" className="skeleton m-4 h-96 rounded-2xl" /> },
);
import { MobileNav } from "@/components/MobileNav";
import { currentSessionUser } from "@/lib/server-api";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { LogoutButton } from "@/components/LogoutButton";

import { ScrollToTop } from "@/components/ScrollToTop";
import { LanguageToggle } from "@/components/LanguageToggle";
import { DeferredBell } from "@/components/DeferredHeader";
import { ThemeToggle } from "@/components/ThemeToggle";
import { DeferredChrome } from "@/components/DeferredChrome";
import { RouteFocus } from "@/components/RouteFocus";
import { RouteChrome } from "@/components/RouteChrome";

export default async function PanelLayout({ children }: { children: React.ReactNode }) {
  const user = await currentSessionUser();
  if (!user) {
    // Wave 76: keep the destination. proxy.ts stamps the requested
    // path+query; only a plain internal path is honoured (no
    // protocol-relative //host, no backslash spelling, never /login
    // itself — that would loop), and login re-validates ?next= the
    // same way before navigating.
    const path = (await headers()).get("x-agentic-path") || "";
    const internal =
      /^\/(?![/\\])[^\s\\]*$/.test(path) &&
      path !== "/login" &&
      !path.startsWith("/login?") &&
      !path.startsWith("/login/");
    redirect(internal ? `/login?next=${encodeURIComponent(path)}` : "/login");
  }
  return (
    <div className="grain bg-atmosphere min-h-screen">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <ScrollToTop />
      <RouteFocus />
      <MobileNav />
      {/* Wave 113: rate-limit toast mounts via root DeferredBanners. */}
      <div className="mx-auto grid min-h-screen max-w-[1400px] grid-cols-1 md:grid-cols-[240px_minmax(0,1fr)]">
        <div className="hidden md:block">
          <SideNav />
        </div>
        <main
          id="main-content"
          tabIndex={-1}
          className="min-w-0 px-4 pb-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+3rem)] md:px-8 md:py-8"
        >
          {/* Wave 73: ONE sticky mobile bar (brand + search + bell +
              language + theme, 53px) instead of brand row + a utility
              row wrapping to three rows (230px before the page title
              at 390/360px). Email/Sign out/+Idea move off the bar on
              phones — Sign out and Help live in the More drawer,
              idea capture in the Create sheet; nothing is removed.
              Desktop row is unchanged. */}
          <div className="sticky top-0 z-40 -mx-4 mb-1.5 flex flex-nowrap items-center justify-end gap-1.5 border-b border-stroke bg-background/95 px-3 py-1 text-sm text-foreground/75 backdrop-blur md:static md:mx-0 md:mb-5 md:flex-wrap md:gap-3 md:border-0 md:bg-transparent md:px-0 md:py-0 md:backdrop-blur-none">
            <a href="/dashboard" className="flex min-h-11 min-w-0 flex-1 items-center truncate pr-1 font-serif text-lg text-foreground md:hidden">
              Agentic Panel
            </a>
            <span className="hidden max-w-full break-all md:inline">{user.email}</span>
            <DeferredChrome />
            <DeferredBell zone={user.timezone || "America/New_York"} />
            <LanguageToggle compact />
            <ThemeToggle compact />
            <span className="hidden md:contents"><LogoutButton /></span>
          </div>
          <RouteChrome />
          {children}
        </main>
      </div>
    </div>
  );
}
