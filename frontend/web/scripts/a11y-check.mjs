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
const textTokens = ["foreground", "muted", "muted-2", "accent", "success", "warning", "danger", "nav-active-text", "primary-text"];
for (const [name, t] of Object.entries(themes)) {
  for (const fg of textTokens) {
    for (const bg of ["background", "popover"]) {
      const r = ratio(t[fg], t[bg]);
      if (r < 4.5) fail(`contrast ${name}: --${fg} on --${bg} = ${r.toFixed(2)}:1 (< 4.5)`);
    }
  }
  const focus = ratio(t["accent-2"], t.background);
  if (focus < 3) fail(`contrast ${name}: focus --accent-2 on --background = ${focus.toFixed(2)}:1 (< 3)`);
}

if (failures.length) {
  console.error(`a11y-check: ${failures.length} failure(s)`);
  for (const f of failures) console.error(`  - ${f}`);
  process.exit(1);
}
console.log(`a11y-check: OK (${tsx.length} tsx files, contrast pairs AA in both themes)`);
