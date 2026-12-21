"""Wave 27: keep the seeded browser journey honest between full runs.

The Playwright journey (browser_journey.py) is expensive, so it is not
run on every change and its labels went stale as tabs/wizards landed
(studio AI tab, agent wizard review step, comments pills). These cheap
source checks fail fast when a label or route the journey depends on
disappears, instead of the next full smoke run timing out on it.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend/web/src"
PANEL = SRC / "app/(panel)"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def dictionary(path: Path, decl: str) -> dict[str, str]:
    """Message key -> copy for one locale dictionary.

    Wave 62: English lives in lib/i18n.ts (synchronous); ES/HT live
    in lib/i18n-es.ts / i18n-ht.ts (lazy chunks). The journey runs in
    English, so EN copy must match the labels it clicks, and the
    same keys must exist in ES/HT so the toggle never drops them.
    """
    source = read(path)
    body = source[source.index(decl):]
    ends = [i for i in (body.find("\n};"), body.find("\n} as const;")) if i != -1]
    body = body[:min(ends)]
    return dict(re.findall(r'^\s{2}(\w+): "((?:[^"\\]|\\.)*)"', body, re.M))


def dictionaries() -> dict[str, dict[str, str]]:
    return {
        "en": dictionary(SRC / "lib/i18n.ts", "const en = {"),
        "es": dictionary(SRC / "lib/i18n-es.ts",
                         "const es: Record<MessageKey, string> = {"),
        "ht": dictionary(SRC / "lib/i18n-ht.ts",
                         "const ht: Record<MessageKey, string> = {"),
    }


class JourneyLabelGuardTest(unittest.TestCase):
    def test_every_nav_destination_has_a_route(self) -> None:
        nav = read(SRC / "components/navigation.ts")
        hrefs = re.findall(r'\{ href: "(/[^"]*)", label:', nav)
        self.assertGreaterEqual(len(hrefs), 20, hrefs)
        for href in hrefs:
            route = PANEL / href.strip("/") / "page.tsx"
            self.assertTrue(route.is_file(), f"nav href {href} has no {route}")

    def test_journey_destinations_have_routes(self) -> None:
        from backend.tests.browser_journey import DESTINATIONS

        for path in DESTINATIONS:
            route = PANEL / path.strip("/") / "page.tsx"
            self.assertTrue(route.is_file(), f"journey destination {path} has no route")

    def test_studio_ai_tab_and_wizard_labels(self) -> None:
        # Wave 55 moved tab labels behind i18n keys; Wave 62 split the
        # ES/HT dictionaries into lazy chunks. Assert the contract:
        # component references the keys, EN copy is exactly what the
        # journey clicks, ES/HT carry the same keys.
        workspace = read(PANEL / "studio/StudioWorkspace.tsx")
        self.assertIn("t(locale, tab.labelKey)", workspace)
        dicts = dictionaries()
        for key, english in (("tabSaved", "Saved"),
                             ("tabManual", "Manual Studio"),
                             ("tabAi", "AI Studio")):
            self.assertIn(f'labelKey: "{key}"', workspace)
            self.assertEqual(dicts["en"].get(key), english, f"EN {key}")
            for locale in ("es", "ht"):
                self.assertTrue(dicts[locale].get(key),
                                f"{locale} missing {key}")
        studio = read(PANEL / "studio/StudioClient.tsx")
        for label in ("Topic / Prompt", "Generate a draft to start editing...",
                      "Review draft", "Continue to publish", "Save draft",
                      "Created post #"):
            self.assertIn(label, studio)

    def test_agent_wizard_labels(self) -> None:
        # Wave 113/120: steps 5-6 lazy-load from NewAgentLaterSteps,
        # so "Review & create" lives there, not in page.tsx — the
        # journey still sees it when the Review step renders.
        wizard = (read(PANEL / "agents/new/page.tsx")
                  + read(PANEL / "agents/new/NewAgentLaterSteps.tsx"))
        for label in ("Agent Builder", "Agent Name", "Pages this agent feeds",
                      "Skip to review — use defaults", "Review &amp; create",
                      '"Create Agent"'):
            self.assertIn(label, wizard)

    def test_comments_calendar_analytics_settings_labels(self) -> None:
        comments = read(PANEL / "comments/CommentsClient.tsx")
        for label in ("Suggest reply", "Reply draft", "Reply draft saved.",
                      "Confirm unsent and return to review",
                      "I checked the Facebook conversation", "Comment inbox"):
            self.assertIn(label, comments)
        calendar = read(SRC / "components/ContentCalendar.tsx")
        # Wave 105: calendar labels go through td() i18n now; pin the
        # English fallback the aria-label resolves to.
        for label in ('aria-label={td(locale, "contentCalendar", "Content calendar")}',
                      '"Previous month"',
                      '"Previous week"', '"Next month"', '"Next week"'):
            self.assertIn(label, calendar)
        analytics = read(PANEL / "analytics/page.tsx")
        self.assertIn("measured post", analytics)
        self.assertIn('label: "Engagement"', analytics)
        account = read(PANEL / "account/page.tsx")
        for label in ("Account timezone", "Save preferences",
                      "Account preferences saved.", 'label: "Profile & usage"'):
            self.assertIn(label, account)
        login = read(SRC / "app/login/page.tsx")
        self.assertIn('t(locale, "signInFailed")', login)
        dicts = dictionaries()
        self.assertTrue(
            dicts["en"].get("signInFailed", "").startswith("Sign-in failed"),
            dicts["en"].get("signInFailed"))
        for locale in ("es", "ht"):
            self.assertTrue(dicts[locale].get("signInFailed"),
                            f"{locale} missing signInFailed")
        # Wave 27 app fixes the journey depends on: keyboard hint must
        # not overlay touch UIs, comments refresh must announce loading.
        shortcuts = read(SRC / "components/KeyboardShortcuts.tsx")
        self.assertIn("(hover: hover) and (pointer: fine)", shortcuts)
        self.assertIn("Loading comments…", comments)


if __name__ == "__main__":
    unittest.main()
