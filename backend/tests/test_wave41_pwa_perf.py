"""Wave 41 (+51): PWA/offline/install UX + performance-budget CI contracts.

Wave 51: icons are generated from text SVG (src/lib/app-icon.ts) by
force-static route handlers, because binary PNGs cannot ride the
text-only snapshot push. No icon binary may reappear in public/.


Static guards so the shell can never quietly start caching account
data, lose installability, or drop the budget gate from CI.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "frontend" / "web"
PUBLIC = WEB / "public"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class ManifestContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(read(PUBLIC / "manifest.webmanifest"))

    def test_installable_icons_are_generated_from_text(self):
        # Artwork is text; each icon URL is a force-static route that
        # rasterizes it to an exact-size PNG at build time.
        self.assertTrue((WEB / "src/lib/app-icon.ts").exists())
        sizes, purposes = [], set()
        for icon in self.manifest["icons"]:
            name = icon["src"].lstrip("/")
            self.assertFalse(
                (PUBLIC / name).exists(),
                f"{name}: binary icon in public/ cannot ride the text-only push",
            )
            route = WEB / "src/app" / name / "route.ts"
            self.assertTrue(route.exists(), icon["src"])
            text = read(route)
            self.assertIn("force-static", text, icon["src"])
            call = re.search(r"appIconPngResponse\((\d+),\s*(true|false)\)", text)
            self.assertIsNotNone(call, icon["src"])
            size, maskable = int(call.group(1)), call.group(2) == "true"
            self.assertEqual(icon["sizes"], f"{size}x{size}", icon["src"])
            self.assertEqual(
                "maskable" in icon.get("purpose", "any").split(), maskable, icon["src"]
            )
            sizes.append(size)
            purposes.update(icon.get("purpose", "any").split())
        self.assertTrue(any(s >= 192 for s in sizes))
        self.assertTrue(any(s >= 512 for s in sizes))
        self.assertIn("maskable", purposes)

    def test_shortcuts_and_start_are_real_routes(self):
        def route_exists(url):
            parts = [p for p in url.split("?")[0].split("/") if p]
            return any(
                (WEB / "src/app" / base / Path(*parts) / "page.tsx").exists()
                for base in (".", "(panel)")
            )

        self.assertTrue(route_exists(self.manifest["start_url"]))
        self.assertGreaterEqual(len(self.manifest["shortcuts"]), 3)
        for shortcut in self.manifest["shortcuts"]:
            self.assertTrue(route_exists(shortcut["url"]), shortcut["url"])


class ServiceWorkerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sw = read(PUBLIC / "sw.js")

    def test_never_caches_api_or_pages(self):
        self.assertIn('startsWith("/api/")', self.sw)
        self.assertIn('request.mode === "navigate"', self.sw)
        self.assertIn("/offline.html", self.sw)
        self.assertIn("no-store", self.sw)

    def test_update_handshake_and_own_cache_purge(self):
        self.assertIn("SKIP_WAITING", self.sw)
        self.assertIn("CACHE_PREFIX", self.sw)
        self.assertNotIn("keys.filter((k) => k !== CACHE)", self.sw)

    def test_bounded_cache_and_precache_present(self):
        self.assertIn("MAX_RUNTIME_ENTRIES", self.sw)
        for name in ("offline.html", "manifest.webmanifest"):
            self.assertIn(f'"/{name}"', self.sw)
            self.assertTrue((PUBLIC / name).exists(), name)
        # Precached icons resolve to generated routes, not public files.
        for name in ("app-icon-192.png", "app-icon-512.png", "app-icon-maskable-512.png"):
            self.assertIn(f'"/{name}"', self.sw)
            self.assertTrue((WEB / "src/app" / name / "route.ts").exists(), name)


class InstallUxContract(unittest.TestCase):
    def test_banner_snooze_and_update_copy(self):
        manager = read(WEB / "src/components/PwaManager.tsx")
        ux = read(WEB / "src/lib/pwa-ux.ts")
        self.assertIn("shouldShowInstallBanner", manager)
        self.assertIn("INSTALL_SNOOZE_MS", ux)
        self.assertIn("Reload now", manager)
        self.assertIn("Clear offline shell", manager)
        self.assertIn("Add to Home Screen", ux)

    def test_offline_page_auto_retries(self):
        offline = read(PUBLIC / "offline.html")
        self.assertIn('addEventListener("online"', offline)
        self.assertIn('role="status"', offline)


class PerfBudgetContract(unittest.TestCase):
    def test_budgets_schema_and_ci_wiring(self):
        budgets = json.loads(read(WEB / "scripts/perf-budgets.json"))
        for section in ("public", "build", "routes"):
            self.assertIn(section, budgets)
        self.assertGreater(budgets["routes"]["defaultSyncGzipBytes"], 0)
        package = json.loads(read(WEB / "package.json"))
        self.assertIn("perf-budget.mjs", package["scripts"]["test:perf"])
        self.assertIn("--source-only", package["scripts"]["test:pwa"])
        checks = read(ROOT / ".github/workflows/checks.yml")
        for step in ("npm run test:a11y", "npm run test:pwa", "npm run test:perf"):
            self.assertIn(step, checks)
        # Budget gate must run after the build it measures.
        self.assertLess(checks.index("npm run build"), checks.index("npm run test:perf"))


if __name__ == "__main__":
    unittest.main()
