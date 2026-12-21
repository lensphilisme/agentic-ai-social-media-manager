#!/usr/bin/env node
/**
 * Wave 26 static mobile audit: tap-target / sheet / keyboard / sticky
 * invariants across every route, without a browser. The live 390px
 * Playwright pass measures real rendered sizes; this script is the
 * regression floor that runs anywhere (no deps).
 *
 * Run: node scripts/mobile-audit.mjs
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const failures = [];
const notes = [];
const fail = (msg) => failures.push(msg);

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
}
const srcFiles = walk(join(root, "src"));
const tsx = srcFiles.filter((f) => f.endsWith(".tsx"));
const read = (f) => readFileSync(f, "utf8");
const rel = (f) => f.slice(root.length + 1);

// --- Route inventory: every page is in scope for the tap audit. ---
const pages = tsx.filter((f) => f.endsWith("page.tsx"));
notes.push(`${pages.length} routes inventoried`);

// --- The mobile layer must stay wired: css import order, viewport-fit
// (safe-area insets are 0 without it), keyboard watcher mounted. ---
const layout = read(join(root, "src/app/layout.tsx"));
if (!/import "\.\/globals\.css";\s*\nimport "\.\/mobile\.css";/.test(layout)) {
  fail("layout.tsx: mobile.css must be imported immediately after globals.css");
}
if (!layout.includes('viewportFit: "cover"')) {
  fail("layout.tsx: viewportFit cover missing — safe-area insets resolve to 0");
}
if (!layout.includes("<KeyboardInset />")) {
  fail("layout.tsx: KeyboardInset not mounted — keyboard avoidance is dead");
}
const mobileCss = read(join(root, "src/app/mobile.css"));
for (const needle of [
  "min-width: 44px", // tap targets wide, not just tall
  "dialog:not(.mobile-drawer)", // centred modals become bottom sheets
  "--keyboard-inset", // sheets/sticky bars ride above the keyboard
  'html[data-keyboard-open="true"] .mobile-bottom-nav', // nav hides while typing
  ".sticky-action-bar",
  ".swipe-row",
  ".sheet-handle",
  "overscroll-behavior",
]) {
  if (!mobileCss.includes(needle)) fail(`mobile.css: missing ${needle}`);
}

// --- Small fixed-size buttons are only OK because mobile.css floors
// them at 44px wide; flag any new sub-44 pattern for a human look. ---
for (const file of tsx) {
  const text = read(file);
  for (const m of text.matchAll(/className="[^"]*\b(h-5|h-6|h-7|h-8|w-5|w-6|w-7|w-8)\b[^"]*"/g)) {
    if (/<button/.test(text.slice(Math.max(0, m.index - 200), m.index + 10))) {
      notes.push(`${rel(file)}: small button class (${m[1]}) relies on mobile.css 44px floor`);
    }
  }
  // Fixed bottom chrome must clear the mobile nav + safe area, or it
  // hides under the thumb bar. (KeyboardInset handles typing state.)
  for (const m of text.matchAll(/fixed[^"]*bottom-(?!\[calc\(var\(--mobile-nav-h)/g)) {
    const snippet = text.slice(m.index, m.index + 160);
    if (!snippet.includes("md:") && !snippet.includes("--mobile-nav-h")) {
      notes.push(`${rel(file)}: fixed bottom element without mobile-nav clearance: ${snippet.slice(0, 90)}…`);
    }
  }
  // Tables: mobile card conversion needs data-label per cell or the
  // card shows values with no field names.
  if (text.includes("<table")) {
    // colSpan state rows (loading/empty) are not data cells.
    const tds = (text.match(/<td(?!\s+colSpan)[\s>]/g) || []).length;
    const labels = (text.match(/data-label/g) || []).length;
    if (labels < tds) {
      notes.push(`${rel(file)}: table ${tds} td vs ${labels} data-label (mobile cards may lack field names)`);
    }
  }
  // Dialogs get the bottom-sheet treatment from mobile.css; each one
  // still needs a visible Close affordance (gesture is never the
  // only way out).
  if (/<dialog[\s>]/.test(text) && !/Close|Cancel/.test(text)) {
    fail(`${rel(file)}: <dialog> without a Close affordance`);
  }
}

// --- Swipe safety: the tray commits on tap only. If someone wires a
// swipe-release commit, this catches the shape. ---
const kit = read(join(root, "src/components/MobileKit.tsx"));
if (!kit.includes("Reveal only")) fail("MobileKit: swipe reveal-only contract comment gone");
if (/onPointerUp[\s\S]{0,300}onAction\(\)/.test(kit)) {
  fail("MobileKit: onAction reachable from pointer-up — swipe must never commit");
}

for (const note of notes) console.log(`  note: ${note}`);
if (failures.length) {
  console.error(`mobile-audit: ${failures.length} failure(s)`);
  for (const f of failures) console.error(`  - ${f}`);
  process.exit(1);
}
console.log(`mobile-audit: OK (${pages.length} routes, ${tsx.length} tsx, ${notes.length} notes)`);
