import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agentic AI Social Media Manager",
  description: "Monitor agents, schedules, comments, and analytics.",
};

// Runs before first paint so the chosen theme applies with no flash.
// Preference (light/dark/system) persists in localStorage + cookie;
// default is dark, the original look, until the user picks otherwise.
const themeScript = `(function(){try{var p=localStorage.getItem("theme");if(p!=="light"&&p!=="dark"&&p!=="system"){var m=document.cookie.match(/(?:^|; )theme=(light|dark|system)/);p=m?m[1]:"dark";}var t=p==="system"?(window.matchMedia("(prefers-color-scheme: light)").matches?"light":"dark"):p;document.documentElement.dataset.theme=t;document.documentElement.dataset.themePref=p;}catch(e){document.documentElement.dataset.theme="dark";document.documentElement.dataset.themePref="dark";}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark" data-theme-pref="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="antialiased">{children}</body>
    </html>
  );
}
