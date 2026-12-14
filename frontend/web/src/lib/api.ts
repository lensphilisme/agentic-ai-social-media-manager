export type SessionUser = { id: number; email: string; is_admin: boolean; timezone: string; daily_text_limit: number; daily_image_limit: number };

// Keep private previews on the same origin so the browser sends its session.
export function apiBaseUrl() {
  return "/api/backend";
}

export function mediaPreviewUrl(value: string): string {
  try {
    const path = new URL(value, "https://preview.invalid").pathname;
    if (path.startsWith("/media-files/")) return `${apiBaseUrl()}${path}`;
  } catch { /* The image element will show its fallback. */ }
  return value;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * A 429 is a speed bump, not a logout (2026-12-12 mobile audit): reads
 * retry with backoff and a toast (components/RateLimitToast.tsx) tells
 * the user what is happening. Only a real 401 means "sign in required".
 */
function notifyRateLimited() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("api-rate-limited"));
  }
}

let currentUser: Promise<SessionUser> | null = null;
export function clearSessionCache() { currentUser = null; }

async function sessionUser(): Promise<SessionUser> {
  if (!currentUser) {
    currentUser = (async () => {
      for (let attempt = 0; ; attempt++) {
        const res = await fetch("/api/backend/auth/me", { credentials: "same-origin", cache: "no-store" });
        if (res.ok) return res.json() as Promise<SessionUser>;
        if (res.status === 401 || res.status === 403) throw new Error("Sign in required");
        if (attempt >= 2) throw new Error("Could not verify your session — check your connection and retry.");
        if (res.status === 429) notifyRateLimited();
        await sleep(attempt === 0 ? 800 : 2000);
      }
    })().catch((error: unknown) => { currentUser = null; throw error; });
  }
  return currentUser;
}

async function request<T>(path: string, init?: RequestInit, body?: unknown): Promise<T> {
  const url = new URL(path.startsWith("/") ? path : `/${path}`, "http://internal");
  // Existing UI callers send a demo ID; derive actual ownership from the verified session.
  if (url.searchParams.has("user_id") || (body && typeof body === "object" && "user_id" in body)) {
    const user = await sessionUser();
    if (url.searchParams.has("user_id")) url.searchParams.set("user_id", String(user.id));
    if (body && typeof body === "object" && "user_id" in body) body = { ...body, user_id: user.id };
  }
  const method = (init?.method || "GET").toUpperCase();
  for (let attempt = 0; ; attempt++) {
    const res = await fetch(`/api/backend${url.pathname}${url.search}`, {
      ...init, credentials: "same-origin", cache: "no-store",
      headers: { "content-type": "application/json", ...(init?.headers || {}) },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
    if (res.ok) return res.json() as Promise<T>;
    if (res.status === 401) clearSessionCache();
    if (res.status === 429) {
      notifyRateLimited();
      // Retry idempotent reads only — never re-submit a write.
      if (method === "GET" && attempt < 2) {
        await sleep(attempt === 0 ? 800 : 2000);
        continue;
      }
      throw new Error("Too many requests — wait a moment and try again.");
    }
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
}

export const apiGetJson = <T>(path: string, init?: RequestInit) => request<T>(path, init);
export const apiPostJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "POST", ...init }, body);
export const apiPatchJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "PATCH", ...init }, body);
export const apiDeleteJson = <T>(path: string, init?: RequestInit) => request<T>(path, { method: "DELETE", ...init });
