import { SideNav } from "@/components/SideNav";
import { MobileNav } from "@/components/MobileNav";
import { currentSessionUser } from "@/lib/server-api";
import { redirect } from "next/navigation";
import { LogoutButton } from "@/components/LogoutButton";
import { RateLimitToast } from "@/components/RateLimitToast";
import { ScrollToTop } from "@/components/ScrollToTop";
import { ThemeToggle } from "@/components/ThemeToggle";

export default async function PanelLayout({ children }: { children: React.ReactNode }) {
  const user = await currentSessionUser();
  if (!user) redirect("/login");
  return (
    <div className="grain bg-atmosphere min-h-screen">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <ScrollToTop />
      <MobileNav />
      <RateLimitToast />
      <div className="mx-auto grid min-h-screen max-w-[1400px] grid-cols-1 md:grid-cols-[240px_minmax(0,1fr)]">
        <div className="hidden md:block">
          <SideNav />
        </div>
        <main
          id="main-content"
          className="min-w-0 px-4 py-3 pb-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+3rem)] md:px-8 md:py-8"
        >
          {/* Compact on mobile: email hidden (it is in Account), just
              Sign out — the old stack ate ~190px before content. */}
          <div className="mb-2 flex items-center justify-end gap-3 text-sm text-foreground/75 md:mb-5">
            <span className="hidden max-w-full break-all sm:inline">{user.email}</span>
            <ThemeToggle compact />
            <LogoutButton />
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}
