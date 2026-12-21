#!/usr/bin/env node
/**
 * Wave 41 performance budgets + PWA contract gate for CI.
 *
 * Two layers, both dependency-free:
 *  1. Source/PWA contract (always runs, cheap, pre-build safe):
 *     manifest fields, icons generated from text (Wave 51: route
 *     handlers rasterizing src/lib/app-icon.ts — a binary PNG in
 *     public/ cannot ride the text-only snapshot push and fails here;
 *     declared sizes/purpose must match the route), shortcut/start
 *     URLs that are real app routes,
 *     service-worker guards (never caches /api/, update handshake,
 *     only purges its own caches, bounded runtime cache), precache
 *     files present, offline page auto-retry, and public-asset size
 *     budgets (shell precache must stay small on the device).
 *  2. Build budgets (unless --source-only): total static JS/CSS
 *     (raw + gzip), largest single chunk, and per-route synchronous
 *     client JS gzip from the client-reference manifests — the same
 *     measure scripts/bundle-report.mjs prints, now enforced.
 *     Route budgets: exact-route overrides in perf-budgets.json,
 *     otherwise the default. Checks over 90% of budget warn so a
 *     breach is visible before it lands.
 *
 * Usage:
 *   node scripts/perf-budget.mjs [distDir] [--source-only]
 *        [--budgets path] [--json] [--warn-only]
 * Exit: 0 pass · 1 budget/contract breach · 2 missing build or config.
 * Raising a budget is a deliberate edit to perf-budgets.json with the
 * reason in the commit/PR — never auto-raised by this script.
 */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const args = process.argv.slice(2);
const flag = (name) => args.includes(name);
const optValue = (name) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : null;
};
const distArg = args.find(
  (a, i) => !a.startsWith("--") && args[i - 1] !== "--budgets",
);
const dist = distArg || ".next-build";
const sourceOnly = flag("--source-only");
const asJson = flag("--json");
const warnOnly = flag("--warn-only");
const budgetsPath = optValue("--budgets") || join(root, "scripts/perf-budgets.json");

if (!existsSync(budgetsPath)) {
  console.error(`perf-budget: no budgets file at ${budgetsPath}`);
  process.exit(2);
}
const budgets = JSON.parse(readFileSync(budgetsPath, "utf8"));

const checks = [];
function check(name, actual, budget, unit = "B") {
  const ok = budget === undefined || budget === null || actual <= budget;
  checks.push({
    name,
    actual,
    budget: budget ?? null,
    unit,
    ok,
    pct: budget ? Math.round((actual / budget) * 1000) / 10 : null,
  });
  return ok;
}
const failures = [];
const fail = (msg) => failures.push(msg);

/* ---------- layer 1: source + PWA contract ---------- */
const publicDir = join(root, "public");
const readPublic = (name) => readFileSync(join(publicDir, name), "utf8");
const publicSize = (name) => statSync(join(publicDir, name)).size;

function pngDimensions(path) {
  const buf = readFileSync(path);
  const signature = "89504e470d0a1a0a";
  if (buf.length < 24 || buf.subarray(0, 8).toString("hex") !== signature) {
    return null;
  }
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

function routeExists(urlPath) {
  const clean = urlPath.split(/[?#]/)[0].replace(/\/$/, "") || "/";
  if (clean === "/") return existsSync(join(root, "src/app/page.tsx"));
  const segments = clean.split("/").filter(Boolean);
  const candidates = [
    join(root, "src/app", ...segments, "page.tsx"),
    join(root, "src/app/(panel)", ...segments, "page.tsx"),
  ];
  return candidates.some((c) => existsSync(c));
}

/* Wave 51: icons are generated, not committed binaries. An icon URL
 * resolves to src/app/<name>.png/route.ts calling
 * appIconPngResponse(size, maskable) with force-static; the artwork
 * is the text SVG in src/lib/app-icon.ts. Returns the declared
 * generation spec, or null when no such route exists. */
const generatedIcons = [];
function generatedIconRoute(urlPath) {
  const routeFile = join(root, "src/app", urlPath.replace(/^\//, ""), "route.ts");
  if (!existsSync(routeFile)) return null;
  const text = readFileSync(routeFile, "utf8");
  const call = text.match(/appIconPngResponse\((\d+),\s*(true|false)\)/);
  if (!call || !/force-static/.test(text)) {
    fail(`icon ${urlPath}: route must be force-static appIconPngResponse(size, maskable)`);
    return null;
  }
  if (!existsSync(join(root, "src/lib/app-icon.ts"))) {
    fail("icon artwork src/lib/app-icon.ts missing");
    return null;
  }
  return { size: Number(call[1]), maskable: call[2] === "true" };
}

let manifest;
try {
  manifest = JSON.parse(readPublic("manifest.webmanifest"));
} catch (error) {
  fail(`manifest.webmanifest does not parse: ${error.message}`);
}

if (manifest) {
  for (const field of ["name", "short_name", "start_url", "scope", "display", "icons"]) {
    if (!manifest[field]) fail(`manifest: missing ${field}`);
  }
  if (manifest.start_url && !routeExists(manifest.start_url)) {
    fail(`manifest: start_url ${manifest.start_url} is not an app route`);
  }
  const purposes = new Set();
  let largestIcon = 0;
  for (const icon of manifest.icons || []) {
    const file = join(publicDir, icon.src.replace(/^\//, ""));
    for (const purpose of String(icon.purpose || "any").split(/\s+/)) {
      purposes.add(purpose);
    }
    if (existsSync(file)) {
      // A committed binary cannot ride the text-only snapshot push
      // (Wave 51); icons must be generated from src/lib/app-icon.ts.
      fail(
        `manifest: icon ${icon.src} is a binary file in public/ — ` +
          "generate it via src/app/<name>.png/route.ts instead",
      );
      largestIcon = Math.max(largestIcon, statSync(file).size);
      continue;
    }
    const generated = generatedIconRoute(icon.src);
    if (!generated) {
      fail(`manifest: icon ${icon.src} has no generated route in src/app/`);
      continue;
    }
    generatedIcons.push(icon.src);
    if (icon.sizes && icon.sizes !== `${generated.size}x${generated.size}`) {
      fail(
        `manifest: icon ${icon.src} declares ${icon.sizes} but its route ` +
          `generates ${generated.size}x${generated.size}`,
      );
    }
    const wantsMaskable = String(icon.purpose || "").split(/\s+/).includes("maskable");
    if (wantsMaskable !== generated.maskable) {
      fail(
        `manifest: icon ${icon.src} purpose "${icon.purpose || "any"}" but route ` +
          `maskable=${generated.maskable}`,
      );
    }
  }
  const iconSizes = (manifest.icons || []).map((i) => parseInt(i.sizes, 10));
  if (!iconSizes.some((s) => s >= 192)) fail("manifest: no icon >= 192px (installability)");
  if (!iconSizes.some((s) => s >= 512)) fail("manifest: no icon >= 512px (installability)");
  if (!purposes.has("maskable")) fail("manifest: no maskable icon");
  // Generated icon bytes only exist after a build; layer 2 measures
  // them against largestIconBytes. Source-only runs check any binary
  // icon that slipped back into public/ (already a failure above).
  if (largestIcon > 0) {
    check("public: largest manifest icon", largestIcon, budgets.public?.largestIconBytes);
  }

  for (const shortcut of manifest.shortcuts || []) {
    if (!routeExists(shortcut.url)) {
      fail(`manifest: shortcut "${shortcut.name}" url ${shortcut.url} is not an app route`);
    }
  }
}

const sw = readPublic("sw.js");
const swGuards = [
  [/startsWith\("\/api\/"\)/, "service worker must exclude /api/ from caching"],
  [/SKIP_WAITING/, "service worker must support the SKIP_WAITING update handshake"],
  [/CACHE_PREFIX/, "service worker must only purge its own caches"],
  [/MAX_RUNTIME_ENTRIES/, "service worker runtime cache must be bounded"],
  [/mode === "navigate"/, "service worker must handle navigations network-first"],
  [/offline\.html/, "service worker must fall back to the offline page"],
];
for (const [pattern, message] of swGuards) {
  if (!pattern.test(sw)) fail(`sw.js: ${message}`);
}
if (/skipWaiting\(\)\s*\)?\s*;?\s*\n?\s*\}\s*\)\s*;\s*\n\}\);\n\nself\.addEventListener\("activate"/.test(sw)) {
  fail("sw.js: install must not skipWaiting unconditionally (update banner owns it)");
}

const precacheMatch = sw.match(/const PRECACHE = \[([\s\S]*?)\];/);
const precache = precacheMatch
  ? [...precacheMatch[1].matchAll(/"([^"]+)"/g)].map((m) => m[1])
  : [];
if (!precache.length) fail("sw.js: PRECACHE list not found");
let precacheBytes = 0;
const precacheGenerated = [];
for (const url of precache) {
  const file = join(publicDir, url.replace(/^\//, ""));
  if (existsSync(file)) precacheBytes += statSync(file).size;
  else if (generatedIconRoute(url)) precacheGenerated.push(url);
  else fail(`sw.js: precached ${url} missing from public/ and src/app/`);
}
// Generated precache icons are measured in layer 2 (build output);
// source-only precacheBytes covers the static files only.
check("public: service-worker precache total", precacheBytes, budgets.public?.precacheBytes);
check("public: sw.js", publicSize("sw.js"), budgets.public?.serviceWorkerBytes);
check("public: offline.html", publicSize("offline.html"), budgets.public?.offlinePageBytes);
check("public: manifest.webmanifest", publicSize("manifest.webmanifest"), budgets.public?.manifestBytes);

const offline = readPublic("offline.html");
if (!offline.includes('addEventListener("online"')) {
  fail("offline.html: must auto-retry when the connection returns");
}
if (!/role="status"/.test(offline)) {
  fail("offline.html: status line must be a live region");
}

const fontsDir = join(publicDir, "fonts");
if (existsSync(fontsDir)) {
  const fontsBytes = readdirSync(fontsDir).reduce(
    (sum, name) => sum + statSync(join(fontsDir, name)).size,
    0,
  );
  check("public: fonts total", fontsBytes, budgets.public?.fontsBytes);
}

/* ---------- layer 2: build budgets ---------- */
let routes = [];
if (!sourceOnly) {
  const appDir = join(root, dist, "server", "app");
  const staticDir = join(root, dist, "static");
  if (!existsSync(appDir) || !existsSync(staticDir)) {
    console.error(
      `perf-budget: no build at ${dist} — run \`npm run build\` first, or pass --source-only.`,
    );
    process.exit(2);
  }

  const walk = (dir, out = []) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name);
      if (entry.isDirectory()) walk(path, out);
      else out.push(path);
    }
    return out;
  };

  const sizeCache = new Map();
  const sizes = (file) => {
    if (!sizeCache.has(file)) {
      const buf = readFileSync(file);
      sizeCache.set(file, { raw: buf.length, gz: gzipSync(buf).length });
    }
    return sizeCache.get(file);
  };

  // Wave 51: generated icons prerender to server/app/<name>.png.body;
  // measure real bytes + IHDR dimensions against the manifest spec
  // and the same public budgets the binary icons were held to.
  let generatedLargest = 0;
  let generatedPrecacheBytes = 0;
  for (const src of generatedIcons) {
    const name = src.replace(/^\//, "");
    const body = join(appDir, `${name}.body`);
    if (!existsSync(body)) {
      fail(`build: generated icon ${src} missing from build output (${name}.body)`);
      continue;
    }
    const bytes = statSync(body).size;
    generatedLargest = Math.max(generatedLargest, bytes);
    if (precacheGenerated.includes(src)) generatedPrecacheBytes += bytes;
    const spec = generatedIconRoute(src);
    const dims = pngDimensions(body);
    if (!dims || !spec || dims.width !== spec.size || dims.height !== spec.size) {
      fail(
        `build: generated icon ${src} is ` +
          (dims ? `${dims.width}x${dims.height}` : "not a PNG") +
          `, route declares ${spec ? spec.size : "?"}px`,
      );
    }
  }
  if (generatedIcons.length) {
    check("build: largest generated icon", generatedLargest, budgets.public?.largestIconBytes);
    check(
      "build: precache total incl generated icons",
      precacheBytes + generatedPrecacheBytes,
      budgets.public?.precacheBytes,
    );
  }

  const staticFiles = walk(staticDir);
  const totals = { js: { raw: 0, gz: 0, files: 0 }, css: { raw: 0, gz: 0, files: 0 } };
  let largestChunk = { file: "", gz: 0 };
  for (const file of staticFiles) {
    const kind = file.endsWith(".js") ? "js" : file.endsWith(".css") ? "css" : null;
    if (!kind) continue;
    const s = sizes(file);
    totals[kind].raw += s.raw;
    totals[kind].gz += s.gz;
    totals[kind].files += 1;
    if (kind === "js" && s.gz > largestChunk.gz) {
      largestChunk = { file: file.slice(staticDir.length + 1), gz: s.gz };
    }
  }
  check("build: total static JS gzip", totals.js.gz, budgets.build?.totalJsGzipBytes);
  check("build: total static JS raw", totals.js.raw, budgets.build?.totalJsRawBytes);
  check("build: total static CSS gzip", totals.css.gz, budgets.build?.totalCssGzipBytes);
  check(
    `build: largest JS chunk gzip (${largestChunk.file})`,
    largestChunk.gz,
    budgets.build?.largestChunkGzipBytes,
  );

  const chunkSizes = (chunk) => {
    const file = join(root, dist, chunk.replace(/^\/?_next\//, ""));
    return existsSync(file) ? sizes(file) : { raw: 0, gz: 0 };
  };

  routes = walk(appDir)
    .filter((f) => f.endsWith("page_client-reference-manifest.js"))
    .map((file) => {
      const route =
        file.slice(appDir.length).replace(/\/page_client-reference-manifest\.js$/, "") || "/";
      const text = readFileSync(file, "utf8");
      const sync = new Set();
      for (const match of text.matchAll(/"chunks":\[([^\]]*)\],"async":(true|false)/g)) {
        if (match[2] !== "false") continue;
        for (const chunk of match[1].matchAll(/"([^"]+\.js)"/g)) sync.add(chunk[1]);
      }
      const gz = [...sync].reduce((sum, c) => sum + chunkSizes(c).gz, 0);
      const raw = [...sync].reduce((sum, c) => sum + chunkSizes(c).raw, 0);
      return { route, syncChunks: sync.size, raw, gz };
    })
    .sort((a, b) => b.gz - a.gz);

  if (!routes.length) fail("build: no page client-reference manifests found");
  for (const row of routes) {
    const budget =
      budgets.routes?.overrides?.[row.route] ?? budgets.routes?.defaultSyncGzipBytes;
    check(`route ${row.route} sync JS gzip`, row.gz, budget);
  }
}

/* ---------- report ---------- */
const breached = checks.filter((c) => !c.ok);
const nearLimit = checks.filter((c) => c.ok && c.pct !== null && c.pct > 90).length;
const kb = (n) => `${(n / 1024).toFixed(1)}kB`;

if (asJson) {
  console.log(
    JSON.stringify(
      { ok: !breached.length && !failures.length, checks, failures, routes },
      null,
      2,
    ),
  );
} else {
  console.log(
    `perf-budget: ${checks.length} budget checks (${nearLimit} near limit), ${failures.length} contract failure(s)` +
      (sourceOnly ? " (source-only)" : `, ${routes.length} routes`),
  );
  for (const c of checks) {
    if (c.name.startsWith("route ") && c.ok && c.pct <= 90) continue;
    const mark = c.ok ? (c.pct > 90 ? "WARN" : " ok ") : "FAIL";
    console.log(
      `  ${mark} ${c.name}: ${kb(c.actual)}` +
        (c.budget ? ` / ${kb(c.budget)} (${c.pct}%)` : " (no budget)"),
    );
  }
  if (routes.length) {
    const top = routes.slice(0, 5);
    console.log(
      `  heaviest routes (sync gzip): ${top.map((r) => `${r.route} ${kb(r.gz)}`).join(" · ")}`,
    );
  }
  for (const f of failures) console.error(`  FAIL ${f}`);
}

const failed = breached.length > 0 || failures.length > 0;
if (failed && !warnOnly) process.exit(1);
if (!asJson) {
  if (failed && warnOnly) console.log("perf-budget: breaches present (--warn-only, not failing)");
  else if (!failed) console.log("perf-budget: PASS");
}
