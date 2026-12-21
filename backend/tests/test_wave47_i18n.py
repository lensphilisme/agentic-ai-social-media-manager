"""WAVE 62: ES/HT dictionaries split into lib/i18n-es.ts / i18n-ht.ts
lazy chunks (EN stays synchronous in lib/i18n.ts) to bring panel
routes back under the sync-JS perf budget; parity/coverage checks
below follow the dictionaries to their new files, plus a lazy-load
contract test so they cannot creep back into the sync chunk.
WAVE 47 i18n ES/HT UI chrome + plain-language sweep (local).
WAVE 55 round 2: GlobalSearch / HelpCenter chrome / NotificationBell /
login / dashboard+studio headers; quick-action copy re-keyed from
href to stable id so create-post can target /studio?tab=manual.
WAVE 80 round 3: deep page bodies (studio Manual/AI, comments,
calendar, agents list/editor, notifications centre) via td() in
lib/i18n-deep.ts — English inline at the call site so the sync
chrome dictionary does not grow (agents/new perf headroom), ES/HT
in the lazy packs' `deep` dictionaries. Parity below extracts
every td()/DT/deepKey call site and requires exact key +
placeholder agreement with both packs, and no stale pack keys.

Static contracts, no backend import:
- en/es/ht message dictionaries have identical keys and identical
  {placeholder} sets per key (a missing key would render English
  silently; a missing placeholder would drop the label name);
- every navigation href and quick-action id has ES and HT copy,
  and no stale copy survives a nav/action rename;
- the toggle is wired into the panel header, persists per device,
  and sets <html lang> for screen readers;
- help has a findable language topic (ES/HT keywords) and the
  ES/HT guide documents the toggle + plain-language glossary.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "frontend" / "web" / "src"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def block(source: str, start: str) -> str:
    """Source slice from `start` to the next top-level const/export."""
    i = source.index(start)
    j = source.find("\nconst ", i + len(start))
    k = source.find("\nexport ", i + len(start))
    ends = [x for x in (j, k) if x != -1]
    return source[i:min(ends) if ends else len(source)]


def message_keys(source: str, decl: str) -> dict[str, set[str]]:
    body = block(source, decl)
    out = {}
    for key, value in re.findall(r'^\s{2}(\w+): "((?:[^"\\]|\\.)*)"', body, re.M):
        out[key] = set(re.findall(r"\{(\w+)\}", value))
    return out


class Wave47I18nTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i18n = read(WEB / "lib" / "i18n.ts")
        cls.i18n_es = read(WEB / "lib" / "i18n-es.ts")
        cls.i18n_ht = read(WEB / "lib" / "i18n-ht.ts")
        cls.navigation = read(WEB / "components" / "navigation.ts")

    def test_message_key_and_placeholder_parity(self):
        en = message_keys(self.i18n, "const en = {")
        es = message_keys(self.i18n_es, "const es: Record<MessageKey, string> = {")
        ht = message_keys(self.i18n_ht, "const ht: Record<MessageKey, string> = {")
        # Wave 47 shipped 50+; Wave 55 round 2 adds ~78 more.
        self.assertGreaterEqual(len(en), 120)
        self.assertEqual(set(en), set(es), "ES keys drifted from EN")
        self.assertEqual(set(en), set(ht), "HT keys drifted from EN")
        for key in en:
            self.assertEqual(en[key], es[key], f"ES placeholders for {key}")
            self.assertEqual(en[key], ht[key], f"HT placeholders for {key}")
        # Translations are real, not English copies (proper nouns aside).
        for key in ("save", "cancel", "search", "paused", "published", "loginHelp"):
            self.assertNotIn(f'{key}: "{key}"', self.i18n_es + self.i18n_ht)

    def test_nav_and_quick_copy_cover_every_href(self):
        nav_src = block(self.navigation, "export const navigation")
        nav_hrefs = set(re.findall(r'\{ href: "([^"]+)", label:', nav_src))
        quick_src = block(self.navigation, "export const quickActions")
        # Wave 55: copy keyed by stable id, never href (hrefs carry
        # query state like ?tab=manual and must stay free to change).
        quick_ids = set(re.findall(r'\{ id: "([^"]+)", href:', quick_src))
        self.assertGreaterEqual(len(nav_hrefs), 20)
        self.assertGreaterEqual(len(quick_ids), 8)
        for decl, expected, source in (
            ("const NAV_ES", nav_hrefs, self.i18n_es),
            ("const NAV_HT", nav_hrefs, self.i18n_ht),
            ("const QUICK_ES", quick_ids, self.i18n_es),
            ("const QUICK_HT", quick_ids, self.i18n_ht),
        ):
            keys = set(re.findall(r'^\s{2}"([^"]+)": \{ label:', block(source, decl), re.M))
            self.assertEqual(expected, keys, f"{decl} coverage")
        self.assertIn("copy[action.id]", self.i18n)
        self.assertNotIn("copy[action.href]", self.i18n)
        # Wave 53 residual closed: create lands on Manual, not Saved.
        self.assertIn(
            '{ id: "create-post", href: "/studio?tab=manual"', self.navigation)
        for decl, source in (("const GROUP_ES", self.i18n_es),
                             ("const GROUP_HT", self.i18n_ht)):
            groups = set(re.findall(r'^\s{2}"?([\w &]+)"?: "', block(source, decl), re.M))
            self.assertEqual({"Run", "Create", "Engage", "Plan & grow", "System"}, groups, decl)

    def test_es_ht_are_lazy_chunks_not_sync(self):
        # Wave 62 perf contract: dictionaries must not ride the
        # synchronous chunk; EN stays sync as the fallback.
        for decl in ("const es:", "const ht:", "const NAV_ES",
                     "const NAV_HT", "const QUICK_ES", "const QUICK_HT"):
            self.assertNotIn(decl, self.i18n, decl)
        self.assertIn("const en = {", self.i18n)
        self.assertIn('import("./i18n-es")', self.i18n)
        self.assertIn('import("./i18n-ht")', self.i18n)
        self.assertIn("export function loadLocale", self.i18n)
        # English fallback while a pack loads; arrival re-renders.
        self.assertIn("bundles[locale]?.messages[key] ?? en[key]",
                      self.i18n)
        hook = read(WEB / "components" / "useLocale.ts")
        self.assertIn("getLocaleSnapshot", hook)
        self.assertIn("loadLocale(locale)", hook)
        # No wrong-language flash for a persisted ES/HT choice: the
        # root layout pre-paint script holds the body until the pack
        # lands, and loadLocale releases the hold (success or fail).
        root = read(WEB / "app" / "layout.tsx")
        self.assertIn("agentic:ui-locale", root)
        self.assertIn("data-locale-pending", root)
        self.assertIn("delete document.documentElement.dataset.localePending",
                      self.i18n)
        for source in (self.i18n_es, self.i18n_ht):
            self.assertIn("export const bundle: LocaleBundle", source)
        # Same wave: HELP_TOPICS (~21kB) must stay in the lazy
        # HelpCenter chunk. Sync surfaces fire openHelp via the
        # light lib/help-open module, never lib/help-content.
        for rel in ("components/HelpTip.tsx", "components/CloneButton.tsx",
                    "components/OnboardingChecklist.tsx"):
            src = read(WEB / rel)
            self.assertIn('from "@/lib/help-open"', src, rel)
            self.assertNotIn('from "@/lib/help-content"', src, rel)

    def test_toggle_wired_and_persists(self):
        layout = read(WEB / "app" / "(panel)" / "layout.tsx")
        self.assertIn("LanguageToggle compact", layout)
        toggle = read(WEB / "components" / "LanguageToggle.tsx")
        self.assertIn("aria-pressed", toggle)
        self.assertIn("LOCALE_NAMES[option]", toggle)
        hook = read(WEB / "components" / "useLocale.ts")
        self.assertIn("useSyncExternalStore", hook)
        self.assertIn("document.documentElement.lang", hook)
        self.assertIn('LOCALE_STORAGE_KEY = "agentic:ui-locale"', self.i18n)
        # UI language must stay independent of caption language.
        self.assertIn("does NOT change caption language", self.i18n)

    def test_chrome_surfaces_use_localized_copy(self):
        side = read(WEB / "components" / "SideNav.tsx")
        mobile = read(WEB / "components" / "MobileNav.tsx")
        for src, name in ((side, "SideNav"), (mobile, "MobileNav")):
            self.assertIn("localizedNavigation(locale)", src, name)
            self.assertIn("groupLabel(locale", src, name)
        self.assertIn("localizedQuickActions(locale)", mobile)

    def test_wave55_surfaces_use_localized_copy(self):
        surfaces = {
            "GlobalSearch": ("components/GlobalSearch.tsx",
                             ["localizedQuickActions(locale)", "localizedNavigation(locale)",
                              't(locale, "searchPlaceholder")', 't(locale, "quickActions")']),
            "HelpCenter": ("components/HelpCenter.tsx",
                           ['t(locale, "help")', "CATEGORY_KEYS", "shortcutLabel"]),
            "NotificationBell": ("components/NotificationBell.tsx",
                                 ['t(locale, "notifications")', "KIND_KEYS", "actionKey"]),
            "login": ("app/login/page.tsx",
                      ["LanguageToggle compact", 't(locale, "signIn")',
                       't(locale, "signInFailed")']),
            "DashboardChrome": ("app/(panel)/dashboard/DashboardChrome.tsx",
                                ['t(locale, "createPost")', 't(locale, "keyNumbers")',
                                 'href="/studio?tab=manual"']),
            "StudioWorkspace": ("app/(panel)/studio/StudioWorkspace.tsx",
                                ['t(locale, "contentStudio")', "labelKey"]),
            "StatCard": ("components/StatCard.tsx", ['t(locale, "openCard")']),
            "ActionButton": ("components/ActionButton.tsx",
                             ['t(locale, "actionStarted")']),
        }
        for name, (rel, needles) in surfaces.items():
            src = read(WEB / rel)
            self.assertIn("useLocale", src, name)
            for needle in needles:
                self.assertIn(needle, src, f"{name}: {needle}")
        # The old English chrome strings must not creep back.
        bell = read(WEB / "components/NotificationBell.tsx")
        self.assertNotIn("Mark all read", bell)
        search = read(WEB / "components/GlobalSearch.tsx")
        self.assertNotIn('"Quick actions"', search)
        self.assertNotIn("quickActions }", search)  # localized variant only
        login = read(WEB / "app/login/page.tsx")
        self.assertNotIn(">Sign in<", login)


    # ---- Wave 80 deep-body i18n ----
    DEEP_SURFACES = [
        "components/NotificationsCenter.tsx",
        "components/AgentListClient.tsx",
        "components/InfluencerListClient.tsx",
        # Wave 112: influencer header/intro + editor/detail/create.
        "components/InfluencerEditor.tsx",
        "components/InfluencerForm.tsx",
        "components/InfluencerDetailSections.tsx",
        "app/(panel)/influencers/page.tsx",
        "app/(panel)/influencers/new/page.tsx",
        "app/(panel)/influencers/[id]/page.tsx",
        "components/AgentControls.tsx",
        "components/CloneButton.tsx",
        "components/RunAgentButton.tsx",
        "components/AgentWorkflow.tsx",
        "components/AgentEditor.tsx",
        "components/ContentCalendar.tsx",
        "app/(panel)/agents/page.tsx",
        "app/(panel)/notifications/page.tsx",
        "app/(panel)/scheduler/page.tsx",
        "app/(panel)/studio/StudioClient.tsx",
        "app/(panel)/studio/ManualStudio.tsx",
        "app/(panel)/comments/page.tsx",
        "app/(panel)/comments/CommentsClient.tsx",
    ]

    def _deep_call_sites(self):
        """key -> English text, from every td()/DT/deepKey call site."""
        sites = {}
        def add(key, en, where):
            en = json.loads(f'"{en}"') if "\\" in en else en
            if key in sites:
                self.assertEqual(sites[key], en,
                                 f"{key}: call sites disagree on English ({where})")
            sites[key] = en
        for rel in self.DEEP_SURFACES:
            src = read(WEB / rel)
            for key, en in re.findall(
                    r'td\(locale, "(\w+)", "((?:[^"\\]|\\.)*)"', src):
                add(key, en, rel)
            for key, en in re.findall(
                    r'<DT k="(\w+)" en=\{"((?:[^"\\]|\\.)*)"\}', src):
                add(key, en, rel)
            for en, key in re.findall(r'label="([^"]+)" deepKey="(\w+)"', src):
                add(key, en, rel)
            # Wave 112: tab/step label+hint key records (ids stable).
            for key, en in re.findall(
                    r'(?:labelKey|hintKey): "(\w+)", (?:labelEn|hintEn): "([^"]+)"', src):
                add(key, en, rel)
            # Wave 112: editor status label key pairs.
            for key, en in re.findall(r'\["(status\w+)", "([^"]+)"\]', src):
                add(key, en, rel)
        # AgentWorkflow step labels live in a typed EN record.
        workflow = read(WEB / "components/AgentWorkflow.tsx")
        for key, en in re.findall(r'(wf\w+): "([^"]+)"', workflow):
            add(key, en, "AgentWorkflow STEP_EN")
        return sites

    def test_wave80_deep_key_and_placeholder_parity(self):
        sites = self._deep_call_sites()
        self.assertGreaterEqual(len(sites), 480)
        es = message_keys(self.i18n_es, "const DEEP_ES: Record<string, string> = {")
        ht = message_keys(self.i18n_ht, "const DEEP_HT: Record<string, string> = {")
        self.assertEqual(set(sites), set(es), "ES deep keys drifted from call sites")
        self.assertEqual(set(sites), set(ht), "HT deep keys drifted from call sites")
        for key, en in sites.items():
            want = set(re.findall(r"\{(\w+)\}", en))
            self.assertEqual(want, es[key], f"ES placeholders for deep {key}")
            self.assertEqual(want, ht[key], f"HT placeholders for deep {key}")
        # Deep keys never shadow chrome keys (two dictionaries, one
        # meaning per key name across the app).
        chrome = message_keys(self.i18n, "const en = {")
        self.assertFalse(set(sites) & set(chrome))

    def test_wave80_deep_is_lazy_not_sync(self):
        # English deep text stays at call sites; the sync chrome
        # module must not grow a deep dictionary (perf headroom).
        self.assertNotIn("DEEP_ES", self.i18n)
        self.assertNotIn("DEEP_HT", self.i18n)
        self.assertIn("deep: Record<string, string>", self.i18n)
        self.assertIn("export const bundles", self.i18n)
        deep = read(WEB / "lib" / "i18n-deep.ts")
        self.assertIn("bundles[locale]?.deep[key] ?? en", deep)
        for source, name in ((self.i18n_es, "DEEP_ES"), (self.i18n_ht, "DEEP_HT")):
            self.assertIn(f"const {name}: Record<string, string>", source)
            self.assertIn(f"deep: {name}", source)
        # Server page headers bridge through DT; client surfaces
        # read the locale themselves.
        bridge = read(WEB / "components/LocalizedDeep.tsx")
        self.assertIn("useLocale", bridge)
        self.assertIn("td(locale, k, en, vars)", bridge)

    def test_wave80_surfaces_use_localized_copy(self):
        for rel in self.DEEP_SURFACES:
            src = read(WEB / rel)
            self.assertTrue("td(locale," in src or "<DT " in src
                            or "deepKey=" in src, rel)
        # The old English deep-body strings must not creep back.
        centre = read(WEB / "components/NotificationsCenter.tsx")
        self.assertNotIn(">Mark selected read<", centre)
        self.assertNotIn(">All severities<", centre)
        calendar = read(WEB / "components/ContentCalendar.tsx")
        self.assertNotIn(">Content calendar<", calendar)
        self.assertIn("weekdayNames(locale)", calendar)
        agents = read(WEB / "components/AgentListClient.tsx")
        self.assertNotIn(">Pause selected<", agents)
        studio = read(WEB / "app/(panel)/studio/StudioClient.tsx")
        self.assertNotIn(">Publish now<", studio)
        manual = read(WEB / "app/(panel)/studio/ManualStudio.tsx")
        self.assertNotIn(">Manual Studio — do it by hand<", manual)
        comments = read(WEB / "app/(panel)/comments/CommentsClient.tsx")
        self.assertNotIn(">Comment inbox<", comments)
        self.assertNotIn('label="Filter by agent"', comments)
        # Wizard stays i18n-free (shared sync chunk; agents/new
        # headroom): callers pass localized labels as props.
        # Wave 112: influencer deep surfaces stay localized.
        inf_page = read(WEB / "app/(panel)/influencers/page.tsx")
        self.assertNotIn('title="Influencers"', inf_page)
        self.assertNotIn(">Create influencer<", inf_page)
        editor = read(WEB / "components/InfluencerEditor.tsx")
        self.assertNotIn(">Save identity<", editor)
        self.assertNotIn('label="Influencer settings"', editor)
        form = read(WEB / "components/InfluencerForm.tsx")
        self.assertNotIn('skipLabel="Skip to review', form)
        self.assertNotIn('setError("Give the influencer a name.")', form)
        detail = read(WEB / "app/(panel)/influencers/[id]/page.tsx")
        self.assertNotIn(">Back to influencers<", detail)
        wizard = read(WEB / "components/Wizard.tsx")
        self.assertNotIn("i18n-deep", wizard)
        self.assertIn("stepLabel?", wizard)

    def test_help_and_docs_plain_language(self):
        help_src = read(WEB / "lib" / "help-content.ts")
        self.assertIn('id: "language"', help_src)
        self.assertIn("kreyòl", help_src)
        # Jargon renamed in the sweep; ids stay stable for deep links.
        self.assertIn('id: "comments-triage", title: "Sort comments fast', help_src)
        self.assertIn('id: "quota-ai-keys", title: "Daily limits', help_src)
        guide = read(ROOT / "docs" / "USER_GUIDE_ES_HT.md")
        self.assertIn("Idioma de la app / Lang aplikasyon an", guide)
        self.assertIn("Palabras simples / Mo senp", guide)
        self.assertIn("no cambia el idioma de tus", guide)
        self.assertIn("pa chanje lang pòs ou yo", guide)


if __name__ == "__main__":
    unittest.main()
