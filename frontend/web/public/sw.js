/* Offline shell for the Agentic Panel PWA (Wave 41, shell v2).
 *
 * Caches ONLY public static assets (the offline page, manifest, app
 * icons, hashed Next.js bundles, fonts, public images). Authenticated
 * API responses (/api/...) and page HTML are NEVER cached: navigations
 * are network-first and fall back to the static offline page, so no
 * account data is stored on the device and signing out leaves nothing
 * private behind.
 *
 * Update flow: a new worker waits instead of seizing open tabs. The
 * panel shows "Update ready" and only then posts SKIP_WAITING, so a
 * deploy never swaps code under a half-filled form. First install
 * still activates immediately (nothing to wait behind).
 */
const VERSION = "v2";
const CACHE = `agentic-shell-${VERSION}`;
const CACHE_PREFIX = "agentic-shell-";
const PRECACHE = [
  "/offline.html",
  "/manifest.webmanifest",
  "/app-icon-192.png",
  "/app-icon-512.png",
  "/app-icon-maskable-512.png",
];
/* Runtime entries are trimmed oldest-first so hashed bundles from old
 * deploys cannot grow the shell without bound on the device. */
const MAX_RUNTIME_ENTRIES = 160;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then(async (cache) => {
      // One missing optional asset must not sink the whole shell;
      // the offline page is the only hard requirement.
      const results = await Promise.allSettled(
        PRECACHE.map((url) => cache.add(url)),
      );
      const offline = results[0];
      if (offline.status === "rejected") throw offline.reason;
    }),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE)
          .map((k) => caches.delete(k)),
      );
      if (self.registration.navigationPreload) {
        await self.registration.navigationPreload.enable().catch(() => {});
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
  if (event.data && event.data.type === "GET_VERSION" && event.ports[0]) {
    event.ports[0].postMessage({ version: VERSION });
  }
});

function isHashedBundle(url) {
  return url.pathname.startsWith("/_next/static/");
}

function isStaticAsset(url) {
  return (
    isHashedBundle(url) ||
    url.pathname.startsWith("/fonts/") ||
    /\.(?:png|jpe?g|webp|avif|svg|ico|woff2?|ttf)$/i.test(url.pathname)
  );
}

function cacheable(response) {
  if (!response || !response.ok || response.type !== "basic") return false;
  const control = response.headers.get("Cache-Control") || "";
  return !/no-store/i.test(control);
}

async function trimCache(cache) {
  const keys = await cache.keys();
  const excess = keys.length - MAX_RUNTIME_ENTRIES;
  if (excess <= 0) return;
  const removable = keys.filter(
    (request) => !PRECACHE.includes(new URL(request.url).pathname),
  );
  await Promise.all(
    removable.slice(0, excess).map((request) => cache.delete(request)),
  );
}

async function putAndTrim(request, response) {
  const cache = await caches.open(CACHE);
  await cache.put(request, response);
  await trimCache(cache);
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Authenticated API: always live, never cached, never served offline.
  if (url.pathname.startsWith("/api/")) return;
  if (request.headers.has("range")) return;

  if (request.mode === "navigate") {
    event.respondWith(
      (async () => {
        try {
          const preload = await event.preloadResponse;
          if (preload) return preload;
          return await fetch(request);
        } catch {
          const cached = await caches.match("/offline.html", {
            ignoreSearch: true,
          });
          return (
            cached ||
            new Response("You are offline.", {
              status: 503,
              headers: { "Content-Type": "text/plain; charset=utf-8" },
            })
          );
        }
      })(),
    );
    return;
  }

  if (!isStaticAsset(url)) return;

  if (isHashedBundle(url)) {
    event.respondWith(
      caches.match(request).then(
        (cached) =>
          cached ||
          fetch(request).then((response) => {
            if (cacheable(response)) {
              event.waitUntil(putAndTrim(request, response.clone()));
            }
            return response;
          }),
      ),
    );
    return;
  }

  // Stable-name assets: stale-while-revalidate so a replaced icon
  // lands without a version bump, offline serves the last copy.
  event.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const cached = await cache.match(request);
      const network = fetch(request)
        .then((response) => {
          if (cacheable(response)) {
            event.waitUntil(putAndTrim(request, response.clone()));
          }
          return response;
        })
        .catch(() => null);
      if (cached) {
        event.waitUntil(network);
        return cached;
      }
      const response = await network;
      return response || new Response("", { status: 504 });
    }),
  );
});
