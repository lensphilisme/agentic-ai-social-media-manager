import type { Metadata, Viewport } from "next";
import "./globals.css";
import "./mobile.css";
import "./design.css";
import { KeyboardInset } from "@/components/KeyboardInset";
import { DeferredBanners } from "@/components/DeferredBanners";

export const metadata: Metadata = {
  title: "Agentic AI Social Media Manager",
  description: "Monitor agents, schedules, comments, and analytics.",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/app-icon-1024.png", apple: "/app-icon-1024.png" },
  appleWebApp: { capable: true, title: "Agentic Panel", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // Wave 26: without viewport-fit=cover every env(safe-area-inset-*)
  // in the app resolves to 0 on notched phones, so the bottom nav and
  // sheets sat under the home indicator. interactiveWidget keeps the
  // layout viewport stable when the keyboard opens (KeyboardInset
  // publishes the inset for sticky bars/sheets instead).
  viewportFit: "cover",
  interactiveWidget: "resizes-visual",
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0b0c10" },
    { media: "(prefers-color-scheme: light)", color: "#f4f1ea" },
  ],
};

// Runs before first paint so the chosen theme applies with no flash.
// Preference (light/dark/system) persists in localStorage + cookie;
// default is dark, the original look, until the user picks otherwise.
const themeScript = `(function(){try{var p=localStorage.getItem("theme");if(p!=="light"&&p!=="dark"&&p!=="system"){var m=document.cookie.match(/(?:^|; )theme=(light|dark|system)/);p=m?m[1]:"dark";}var t=p==="system"?(window.matchMedia("(prefers-color-scheme: light)").matches?"light":"dark"):p;document.documentElement.dataset.theme=t;document.documentElement.dataset.themePref=p;}catch(e){document.documentElement.dataset.theme="dark";document.documentElement.dataset.themePref="dark";}})();`;

// Wave 62: same pre-paint pattern for UI language. Server render is
// English and the ES/HT dictionary is a lazy chunk, so a returning
// ES/HT reader would otherwise see English paint for a beat. If a
// non-English language is stored, set <html lang> truthfully and
// hold the body invisible until loadLocale() lands the pack (it
// clears data-locale-pending; the 1.5s cap here guarantees a failed
// chunk fetch can never blank the page — English fallback shows).
const localeScript = `(function(){try{var l=localStorage.getItem("agentic:ui-locale");if(l==="es"||l==="ht"){document.documentElement.lang=l;document.documentElement.dataset.localePending=l;setTimeout(function(){delete document.documentElement.dataset.localePending;},1500);}}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark" data-theme-pref="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <script dangerouslySetInnerHTML={{ __html: localeScript }} />
        <style>{"html[data-locale-pending] body{visibility:hidden}"}</style>
      </head>
      <body className="antialiased"><KeyboardInset />{children}
        {/* Wave 58: offline + waking-up banners live at the root so
            login (the classic first-load cold start) gets them too,
            not just the panel. Wave 113: DeferredBanners lazy-loads
            them (+ the rate-limit toast) on first event/idle instead
            of riding in every route's sync JS; early events buffer
            and replay, so nothing is swallowed. */}
        <DeferredBanners />
      </body>
    </html>
  );
}
