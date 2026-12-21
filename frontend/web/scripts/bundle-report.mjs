#!/usr/bin/env node
/**
 * Wave 21 bundle report: per-route synchronous client JS from the
 * production build's client-reference manifests (Next 16 / Turbopack
 * no longer prints First Load JS). "Sync" = chunks a route must load
 * before it is interactive; async (next/dynamic) chunks are reported
 * separately so lazy-loading wins are visible, not hidden.
 *
 * Usage: node scripts/bundle-report.mjs [distDir] [--json]
 *   distDir defaults to .next-build (see next.config.ts).
 */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const dist = process.argv[2] && !process.argv[2].startsWith("--") ? process.argv[2] : ".next-build";
const asJson = process.argv.includes("--json");

function manifests(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) manifests(path, out);
    else if (entry.name.endsWith("client-reference-manifest.js")) out.push(path);
  }
  return out;
}

const sizeCache = new Map();
function chunkSizes(chunk) {
  if (!sizeCache.has(chunk)) {
    const file = join(dist, chunk.replace(/^\/?_next\//, ""));
    if (!existsSync(file)) sizeCache.set(chunk, { raw: 0, gz: 0 });
    else {
      const buf = readFileSync(file);
      sizeCache.set(chunk, { raw: buf.length, gz: gzipSync(buf).length });
    }
  }
  return sizeCache.get(chunk);
}

function routeChunks(file) {
  const text = readFileSync(file, "utf8");
  const sync = new Set();
  const asyncChunks = new Set();
  for (const match of text.matchAll(/"chunks":\[([^\]]*)\],"async":(true|false)/g)) {
    const target = match[2] === "true" ? asyncChunks : sync;
    for (const chunk of match[1].matchAll(/"([^"]+\.js)"/g)) target.add(chunk[1]);
  }
  for (const chunk of sync) asyncChunks.delete(chunk);
  const sum = (set) => [...set].reduce(
    (acc, c) => ({ raw: acc.raw + chunkSizes(c).raw, gz: acc.gz + chunkSizes(c).gz }),
    { raw: 0, gz: 0 },
  );
  return { syncChunks: sync.size, sync: sum(sync), asyncChunks: asyncChunks.size, async: sum(asyncChunks) };
}

const appDir = join(dist, "server", "app");
if (!existsSync(appDir)) {
  console.error(`No build found at ${dist} — run \`npm run build\` first.`);
  process.exit(1);
}
const rows = manifests(appDir)
  .filter((f) => f.endsWith("page_client-reference-manifest.js"))
  .map((f) => {
    const route = f.slice(appDir.length).replace(/\/page_client-reference-manifest\.js$/, "") || "/";
    return { route, ...routeChunks(f) };
  })
  .sort((a, b) => b.sync.gz - a.sync.gz);

const staticJs = [];
(function walk(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) walk(path);
    else if (entry.name.endsWith(".js")) staticJs.push(path);
  }
})(join(dist, "static"));
const total = staticJs.reduce(
  (acc, f) => ({ raw: acc.raw + statSync(f).size, gz: acc.gz + gzipSync(readFileSync(f)).length }),
  { raw: 0, gz: 0 },
);

if (asJson) {
  console.log(JSON.stringify({ dist, totalStaticJs: total, routes: rows }, null, 2));
} else {
  const kb = (n) => `${(n / 1024).toFixed(1)}kB`;
  console.log(`Total static JS: ${kb(total.raw)} raw / ${kb(total.gz)} gz (${staticJs.length} files)`);
  console.log("route".padEnd(38), "sync".padStart(16), "async(lazy)".padStart(16));
  for (const r of rows) {
    console.log(
      r.route.padEnd(38),
      `${kb(r.sync.raw)}/${kb(r.sync.gz)}gz`.padStart(16),
      `${kb(r.async.raw)}/${kb(r.async.gz)}gz`.padStart(16),
    );
  }
}
