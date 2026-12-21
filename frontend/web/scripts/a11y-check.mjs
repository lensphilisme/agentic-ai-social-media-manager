#!/usr/bin/env node
/**
 * Grep-based accessibility regression checks + WCAG contrast math for the
 * theme tokens. No dependencies (no axe/playwright in package.json).
 * Run: npm run test:a11y
 *
 * This is a floor, not a substitute for keyboard/screen-reader testing:
 * it catches the regressions this codebase has actually had — unlabeled
 * images, positive tabIndex, tab bars without the roving-tabindex/arrow
 * pattern, dialogs without an accessible name, a skip link whose target
 * cannot take focus, and light/dark token pairs dropping under AA.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const failures = [];
const fail = (msg) => failures.push(msg);

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
}
const tsx = walk(join(root, "src")).filter((f) => f.endsWith(".tsx"));
const read = (f) => readFileSync(f, "utf8");
const rel = (f) => f.slice(root.length + 1);

for (const file of tsx) {
  const text = read(file);
  // Every <img> needs alt (empty alt is allowed only when written explicitly).
  for (const m of text.matchAll(/<img\b[^>]*>/gs)) {
    if (!/\balt=/.test(m[0])) fail(`${rel(file)}: <img> without alt: ${m[0].slice(0, 80)}`);
  }
  // Positive tabIndex breaks logical tab order.
  if (/tabIndex=\{[1-9]|tabIndex="[1-9]/.test(text)) {
    fail(`${rel(file)}: positive tabIndex`);
  }
  // Native dialogs must be named.
  for (const m of text.matchAll(/<dialog\b[^>]*>/gs)) {
    if (!/aria-label(ledby)?=/.test(m[0])) fail(`${rel(file)}: <dialog> without aria-label/labelledby`);
  }
  // role="tab" requires the roving pattern in the same file (directly or
  // via useRovingTabs): tabIndex toggling + arrow-key handling.
  if (/^\s*role="tab"/m.test(text)) {
    const roving = text.includes("useRovingTabs") || (text.includes("tabIndex={") && text.includes("ArrowRight"));
    if (!roving) fail(`${rel(file)}: role="tab" without roving tabindex + arrow keys`);
    if (!text.includes("aria-selected")) fail(`${rel(file)}: role="tab" without aria-selected`);
  }
  // role="menu" promises menuitem children + arrow keys; this app's
  // dropdowns are disclosures/regions, so flag menu roles for review.
  if (text.includes('role="menu"')) fail(`${rel(file)}: role="menu" — use disclosure/region unless menuitem+arrows implemented`);
}

// Skip link target must be focusable.
const layout = read(join(root, "src/app/(panel)/layout.tsx"));
if (!layout.includes('href="#main-content"')) fail("panel layout: skip link missing");
if (!/id="main-content"\s*\n?\s*tabIndex=\{-1\}/.test(layout)) {
  fail("panel layout: #main-content needs tabIndex={-1} so the skip link moves focus");
}
// Global visible-focus rule must cover interactive roles too.
const css = read(join(root, "src/app/globals.css"));
if (!css.includes('[role="tab"]:focus-visible')) fail("globals.css: focus-visible rule missing [role=tab]");
for (const role of ["button", "option", "combobox"]) {
  if (!css.includes(`[role="${role}"]:focus-visible`)) {
    fail(`globals.css: focus-visible rule missing [role=${role}]`);
  }
}

// ---- Wave 9 keyboard/SR regressions (found by the Playwright pass in
// ~/workspace/agentic-mobile-ux-audit/wave9-a11y) ----
const src = (relPath) => read(join(root, "src", relPath));
// type="search" swallows Esc in Chrome: the combobox must close the
// dialog itself or keyboard users are trapped in global search.
const search = src("components/GlobalSearch.tsx");
if (!/event\.key === "Escape"[\s\S]{0,200}close\(\)/.test(search)) {
  fail("GlobalSearch: Escape in the combobox input must close the dialog");
}
if (!search.includes("aria-keyshortcuts")) fail("GlobalSearch: trigger missing aria-keyshortcuts");
// aria-controls must not dangle at a panel that is not rendered yet.
for (const [file, panel] of [
  ["components/NotificationBell.tsx", "notifications-panel"],
  ["components/CaptionStyleEditor.tsx", "caption-font-listbox"],
]) {
  const text = src(file);
  if (text.includes(`aria-controls="${panel}"`)) {
    fail(`${file}: aria-controls="${panel}" dangles while the panel is closed — make it conditional`);
  }
}
// aria-invalid is not supported on role="group".
const pageSelect = src("components/PageMultiSelect.tsx");
if (/role="group"[\s\S]{0,200}aria-invalid/.test(pageSelect)) {
  fail("PageMultiSelect: aria-invalid on role=group (unsupported) — use aria-describedby");
}
// Form errors: announced (role=alert), associated (aria-describedby on
// the fields), and focused so keyboard/SR users land on the summary.
const login = src("app/login/page.tsx");
if (!login.includes('aria-describedby={error ? "login-error"')) {
  fail("login: fields must reference #login-error via aria-describedby");
}
if (!login.includes("errorRef.current?.focus()")) fail("login: error summary must receive focus");
for (const [file, id] of [
  ["app/(panel)/agents/new/page.tsx", "agent-wizard-error"],
  ["components/InfluencerForm.tsx", "influencer-wizard-error"],
]) {
  const text = src(file);
  if (!text.includes(`id="${id}" role="alert" tabIndex={-1}`)) {
    fail(`${file}: #${id} must be a focusable role=alert summary`);
  }
  if (!/errorRef\.current\?\.focus|errRef\.current\?\.focus/.test(text)) {
    fail(`${file}: wizard error summary must receive focus`);
  }
}


// Route/wizard focus must only move on an actual change (remounts and
// StrictMode re-effects stealing focus was a wave-9 finding), and
// RouteFocus must wait for the h1 instead of landing on <main>.
const routeFocus = src("components/RouteFocus.tsx");
if (!routeFocus.includes("previous.current === pathname")) {
  fail("RouteFocus: must guard on pathname actually changing");
}
if (!routeFocus.includes("attempts < 40")) {
  fail("RouteFocus: must retry for the h1 during loading fallbacks");
}
const wizard = src("components/Wizard.tsx");
if (!wizard.includes("previousStep.current === current")) {
  fail("WizardProgress: must only move focus when the step changes");
}
if (!css.includes('input[type="date"]:focus')) {
  fail("globals.css: date/time inputs need :focus outline (segment focus misses :focus-visible)");
}

// ---- Wave 10: backup restore opt-in + calendar chip keyboard move ----
// The restore-posts opt-in must actually send restore_posts (wave 9
// backend supported it, the panel never sent it), with the plain-
// language safety copy tied to the checkbox.
const backup = src("components/BackupPanel.tsx");
if (!backup.includes("restore_posts: restorePosts")) {
  fail("BackupPanel: import must send restore_posts from the opt-in checkbox");
}
if (!backup.includes('aria-describedby="restore-posts-help"') ||
    !backup.includes("nothing posts automatically")) {
  fail("BackupPanel: restore-posts checkbox needs describedby safety copy");
}
if (!backup.includes("media_omitted") || !backup.includes("posts_deduped")) {
  fail("BackupPanel: restore summary must show deduped/media-omitted counts");
}
// Calendar chips: arrow-key reschedule + focus restore after refresh,
// or keyboard users lose focus to <body> on every move.
const calendar = src("components/ContentCalendar.tsx");
if (!calendar.includes("aria-keyshortcuts") || !calendar.includes("ArrowLeft: -1")) {
  fail("ContentCalendar: chips need arrow-key reschedule (aria-keyshortcuts)");
}
if (!calendar.includes("data-calendar-post")) {
  fail("ContentCalendar: moved chip must regain focus after refresh");
}


// ---- Wave 40 accessibility round 2 ----
for (const file of tsx) {
  const text = read(file);
  // A div with role="dialog" aria-modal promises a focus trap it does
  // not have (QuickIdeaCapture: Tab walked the page behind it). Use a
  // native <dialog> + showModal().
  if (text.includes('role="dialog"')) {
    fail(`${rel(file)}: role="dialog" — use native <dialog> showModal() for a real focus trap`);
  }
  // autoFocus steals focus from typing/triage (toast Undo did this).
  if (/\bautoFocus\b/.test(text)) fail(`${rel(file)}: autoFocus steals focus — announce via live region instead`);
  // Explicit smooth scrolling ignores prefers-reduced-motion; the CSS
  // block cannot override the JS option. Route via lib/motion.
  if (text.includes('behavior: "smooth"')) {
    fail(`${rel(file)}: behavior:"smooth" ignores reduced motion — use scrollIntoViewSafe from lib/motion`);
  }
  // amber-400 text is 1.48:1 on the light background.
  if (text.includes("text-amber-400")) fail(`${rel(file)}: text-amber-400 fails light-theme contrast — use var(--accent)`);
  // Table headers need scope so SRs associate cells with columns.
  for (const m of text.matchAll(/<th\b[^>]*>/gs)) {
    if (!/\bscope=/.test(m[0])) fail(`${rel(file)}: <th> without scope: ${m[0].slice(0, 80)}`);
  }
  // New-tab links must say so (sr-only note or aria-label).
  const blanks = (text.match(/target="_blank"/g) || []).length;
  const notes = (text.match(/opens in a new tab/g) || []).length;
  if (blanks > notes) fail(`${rel(file)}: ${blanks} target=_blank link(s) but only ${notes} "(opens in a new tab)" note(s)`);
  // Videos: controls need a name; decorative previews must be hidden.
  for (const m of text.matchAll(/<video\b[^>]*>/gs)) {
    if (/\bcontrols\b/.test(m[0]) && !/aria-label=/.test(m[0])) {
      fail(`${rel(file)}: <video controls> without aria-label`);
    }
    if (!/\bcontrols\b/.test(m[0]) && !/aria-hidden/.test(m[0])) {
      fail(`${rel(file)}: decorative <video> without aria-hidden`);
    }
  }
}
const quickIdea = src("components/QuickIdeaCapture.tsx");
if (!quickIdea.includes("dialog.showModal()") || !quickIdea.includes("triggerRef.current?.focus()")) {
  fail("QuickIdeaCapture: must be a native modal dialog with focus return to the trigger");
}
const shortcuts = src("components/KeyboardShortcuts.tsx");
if (!shortcuts.includes('document.querySelector("dialog[open]")')) {
  fail("KeyboardShortcuts: g+letter/?// must not fire while a modal dialog is open");
}
const sectionTabs = src("components/SectionTabs.tsx");
if (!sectionTabs.includes("useId") || !sectionTabs.includes("panelRendered(t.id) ?")) {
  fail("SectionTabs: ids must be per-instance and aria-controls only for rendered panels");
}
const formKit = src("components/FormKit.tsx");
const formKitToast = src("components/FormKitToast.tsx"); // wave 90 split
const formKitConfirm = src("components/FormKitConfirm.tsx"); // wave 96 split
if (!formKit.includes("aria-autocomplete") || formKit.includes("aria-controls={`${id}-list`}")) {
  fail("FormKit SearchableSelect: aria-autocomplete + conditional aria-controls required");
}
const helpCenter = src("components/HelpCenter.tsx");
if (!helpCenter.includes("backRef.current?.focus()")) {
  fail("HelpCenter: selecting a topic must move focus (result button unmounts)");
}
for (const [file, label] of [
  ["components/LegalPage.tsx", "legal"],
  ["app/login/page.tsx", "login"],
  ["app/not-found.tsx", "not-found"],
]) {
  const text = src(file);
  if (!text.includes('href="#main-content"') || !text.includes('id="main-content"')) {
    fail(`${label}: public page needs a skip link to #main-content`);
  }
}
if (!css.includes("button.underline")) fail("globals.css: underline buttons need the 44px tap-area rule");
if (!css.includes("[tabindex]:focus-visible")) fail("globals.css: focus-visible must cover [tabindex] hosts");

// ---- Wave 43/45 token sweep: every tsx stays token-only ----
// Hardcoded palette hues are tuned for one theme and vanish or fail
// contrast in the other (pale tints on the light ground). Semantic
// state colour goes through the success/warning/danger/accent tokens
// (color-mix tints), neutral fills through surface tokens, dialog
// scrims through --overlay. Wave 45 swept the remainder, so the ban
// now covers all tsx. Exemptions: comments (stripped before testing)
// and media-overlay white/black with opacity (caption preview over
// video, e.g. text-white/70, bg-black/70 — content, not theme
// palette); solid text-white/text-black/bg-black are banned. User
// palette data (caption/template style hex values) is not a class
// and stays allowed; arbitrary-value hex in a class is banned except
// the caption preview stage in CaptionStyleEditor.
const paletteRe =
  /\b(emerald|rose|amber|sky|violet|purple|pink|teal|cyan|lime|orange|fuchsia|indigo|red|green|blue|yellow|slate|gray|zinc|stone|neutral)-\d|bg-white\/|backdrop:bg-black|\b(bg|text)-(white|black)(?![\w/-])|shadow-\[[^\]]*#/;
const hexClassRe = /\b(bg|text|border|ring|fill|stroke)-\[#[0-9a-fA-F]{3,8}\]/;
for (const file of tsx) {
  const text = read(file)
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(?<!:)\/\/.*$/gm, "");
  if (paletteRe.test(text)) {
    fail(`${rel(file)}: hardcoded palette class — use success/warning/danger/accent tokens (color-mix tint) or surface tokens`);
  }
  if (!file.endsWith("components/CaptionStyleEditor.tsx") && hexClassRe.test(text)) {
    fail(`${rel(file)}: arbitrary hex class — use a theme token`);
  }
}

// ---- Wave 79 accessibility round 3 (keyboard walk + SR semantics) ----
// Date/time picker-indicator Tab stop matches :focus-within, not :focus.
if (!css.includes('input[type="date"]:focus-within') || !css.includes('input[type="time"]:focus-within')) {
  fail("globals.css: date/time inputs need :focus-within outline for the picker-indicator Tab stop");
}
// Toast live region must pre-exist the first toast; keyboard dismiss
// must settle focus instead of dropping it to <body>.
if (formKitToast.includes("if (!toasts.length) return null")) {
  fail("FormKit ToastStack: live region must always render (inserted-with-content is missed by SRs)");
}
if (!formKitToast.includes("stack.querySelector")) fail("FormKit ToastStack: keyboard dismiss/undo must settle focus");
// Wave 100: toasts/banners never block primary actions — every fixed
// toast body is pointer-events-none, only its own controls take
// clicks; the help hint auto-hides; stack eviction expires (commits)
// the evicted Undo toast instead of dropping it silently.
for (const [file, label] of [
  ["components/FormKitToast.tsx", "ToastStack"],
  ["components/RateLimitToast.tsx", "rate-limit/offline/slow banners"],
  ["components/SessionExpiredBanner.tsx", "session-expired banner"],
  ["components/PwaManager.tsx", "PWA banners"],
  ["components/KeyboardShortcuts.tsx", "help hint"],
  ["components/PostWorkspace.tsx", "PostWorkspace toast"],
]) {
  if (!src(file).includes("pointer-events-none")) {
    fail(`${label}: toast body must be pointer-events-none (wave 100)`);
  }
}
for (const [file, label] of [
  ["components/FormKitToast.tsx", "ToastStack"],
  ["components/SessionExpiredBanner.tsx", "session-expired banner"],
  ["components/PwaManager.tsx", "PWA banners"],
  ["components/KeyboardShortcuts.tsx", "help hint"],
]) {
  if (!src(file).includes("[&_button]:pointer-events-auto")) {
    fail(`${label}: toast controls must stay clickable (wave 100)`);
  }
}
if (!src("components/KeyboardShortcuts.tsx").includes("setTimeout(() => setShowHint(false), 20000)")) {
  fail("help hint: must auto-hide after 20s (wave 100)");
}
if (!formKitToast.includes("dismiss(evicted.id, true)")) {
  fail("FormKit ToastStack: stack eviction must expire the evicted toast (wave 100)");
}
// CharCount was removed in wave 79 (dead export whose aria-live
// announced every keystroke); keep it from creeping back.
if (formKit.includes("function CharCount")) {
  fail("FormKit CharCount: removed in wave 79 — do not re-add a per-keystroke live region");
}
// ConfirmDialog return focus needs a connected-node fallback.
if (!formKitConfirm.includes("isConnected")) {
  fail("FormKit ConfirmDialog: return-focus must fall back when the invoker unmounted");
}
// Combobox expanded state must be truthful even with no matches, and
// the highlighted option must scroll into view.
if (formKit.includes("aria-expanded={open && filtered.length > 0}")) {
  fail("FormKit SearchableSelect: aria-expanded must reflect open, not match count");
}
if (!formKit.includes('scrollIntoView({ block: "nearest" })')) {
  fail("FormKit SearchableSelect: highlighted option must scroll into view");
}
// HelpTip Esc must return focus when it was inside the tip.
const helpTip = src("components/HelpTip.tsx");
if (!helpTip.includes('querySelector("button")?.focus()')) {
  fail("HelpTip: Escape must return focus to the trigger (More-help unmount drops focus)");
}
// Sidebar complementary landmark must be named.
const sideNav = src("components/SideNav.tsx");
if (!/<aside aria-label=/.test(sideNav)) fail("SideNav: <aside> complementary landmark needs an aria-label");
// Duplicate combobox names on the comments page confuse SR form lists.
const comments = src("app/(panel)/comments/CommentsClient.tsx");
if (!comments.includes('id="bulk-result" role="status" tabIndex={-1}')) {
  fail("CommentsClient: bulk result must be focusable (disabling the bulk button drops focus to body)");
}
if ((comments.match(/<SearchableSelect label="Agent"/g) || []).length > 0) {
  fail("CommentsClient: two comboboxes named \"Agent\" — label rules vs filter distinctly");
}

// ---- Wave 117 a11y/mobile/keyboard sweep regressions ----
// Bulk-select checkboxes were 20x20 tap targets (no wrapping label);
// the label floor must cover width too (notifications label was 20 wide).
if (!css.includes("label:has(>input[type=\"checkbox\"]),label:has(>input[type=\"radio\"]){min-height:44px;min-width:44px")) {
  fail("globals.css: checkbox/radio label floor must be 44px in both dimensions");
}
for (const file of [
  "components/AgentListClient.tsx",
  "components/InfluencerListClient.tsx",
  "app/(panel)/topics/topicsClient.tsx",
  "app/(panel)/topics/TopicsSources.tsx",
  "app/(panel)/ideas/page.tsx",
  "app/(panel)/inspiration/page.tsx",
]) {
  if (!src(file).includes("min-h-11 min-w-11")) {
    fail(`${file}: bulk checkbox needs a 44px label tap target (wave 117)`);
  }
}
// Panel notFound() must not nest the root not-found's second
// <main id="main-content"> + skip link inside the panel layout.
const panelNotFound = src("app/(panel)/not-found.tsx").replace(/\/\*[\s\S]*?\*\//g, "");
if (panelNotFound.includes("<main") || panelNotFound.includes('className="skip-link"')) {
  fail("(panel)/not-found.tsx: must not add a second main/skip link (panel layout provides them)");
}
// TabScroller must fully reveal the active tab, not inline:"nearest"
// (partially visible tab stayed cut at the edge on arrow-key focus).
const tabScroller = src("components/TabScroller.tsx");
if (tabScroller.includes('inline: "nearest"') || !tabScroller.includes("scrollBy")) {
  fail("TabScroller: active tab must be scrolled fully into view (wave 117)");
}
// Global-search listbox is driven from the combobox input; as a Tab
// stop it was a redundant stop with a 1px UA outline.
if (!search.includes('role="listbox"\n            tabIndex={-1}')) {
  fail("GlobalSearch: listbox must not be a Tab stop (tabIndex={-1})");
}
// Engagement next-due card duplicates the list card: field ids differ.
const engagement = src("app/(panel)/engagement/EngagementQueueClient.tsx");
if (!engagement.includes("idSuffix")) {
  fail("EngagementQueueClient: next-due card needs suffixed field ids (duplicate draft-/fail-)");
}
// Scrollable regions Chrome makes focusable need the accent ring.
if (!css.includes("div:focus-visible,ul:focus-visible,pre:focus-visible")) {
  fail("globals.css: scrollable-region focus ring missing (wave 117)");
}

// ---- Contrast: token pairs in both themes, AA 4.5:1 for text ----
function parseColor(value) {
  value = value.trim();
  if (value.startsWith("#")) {
    return [1, 3, 5].map((i) => parseInt(value.slice(i, i + 2), 16)).concat(1);
  }
  const parts = value.match(/[\d.]+/g).map(Number);
  return [parts[0], parts[1], parts[2], parts[3] ?? 1];
}
function composite(fg, bg) {
  const [r, g, b, a] = parseColor(fg);
  const [br, bgc, bb] = parseColor(bg);
  return [r * a + br * (1 - a), g * a + bgc * (1 - a), b * a + bb * (1 - a)];
}
function luminance([r, g, b]) {
  const f = (v) => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}
function ratio(fg, bg) {
  const l1 = luminance(composite(fg, bg));
  const l2 = luminance(composite(bg, bg));
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}
function tokens(block) {
  const out = {};
  for (const m of block.matchAll(/--([\w-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}
const darkBlock = css.match(/:root \{([\s\S]*?)\n\}/)[1];
const lightBlock = css.match(/:root\[data-theme="light"\] \{([\s\S]*?)\n\}/)[1];
const themes = { dark: tokens(darkBlock), light: tokens(lightBlock) };
// Text tokens checked against the surfaces they render on. --accent-2 is
// a focus/graphical colour (3:1), not body text, so it is checked at 3.
const textTokens = ["foreground", "muted", "muted-2", "accent", "success", "warning", "danger", "info", "nav-active-text", "primary-text"];
// Wave 40: check every surface text actually renders on, not just
// background/popover. Translucent surfaces composite over background
// (ratio() composites the bg argument over itself, so pre-composite
// rgba surfaces into an opaque rgb() string first). This caught
// light --success at 4.45:1 on the emerald active-tab tint and the
// light focus ring at 2.81:1 on surface-3.
function surfaceColor(t, bg) {
  if (!t[bg].startsWith("rgba")) return t[bg];
  const [r, g, b] = composite(t[bg], t.background);
  return `rgb(${r}, ${g}, ${b})`;
}
const surfaceTokens = ["background", "popover", "panel", "surface", "surface-2", "surface-3", "inset", "inset-2", "primary-bg", "nav-active-bg"];
for (const [name, t] of Object.entries(themes)) {
  for (const fg of textTokens) {
    for (const bg of surfaceTokens) {
      const r = ratio(t[fg], surfaceColor(t, bg));
      if (r < 4.5) fail(`contrast ${name}: --${fg} on --${bg} = ${r.toFixed(2)}:1 (< 4.5)`);
    }
  }
  // Focus ring + chart lines are graphical objects: 3:1 (WCAG 1.4.11).
  for (const fg of ["accent-2", "chart-line", "chart-line-2"]) {
    for (const bg of surfaceTokens) {
      const r = ratio(t[fg], surfaceColor(t, bg));
      if (r < 3) fail(`contrast ${name}: graphical --${fg} on --${bg} = ${r.toFixed(2)}:1 (< 3)`);
    }
  }
}

if (failures.length) {
  console.error(`a11y-check: ${failures.length} failure(s)`);
  for (const f of failures) console.error(`  - ${f}`);
  process.exit(1);
}
console.log(`a11y-check: OK (${tsx.length} tsx files, contrast pairs AA in both themes)`);
