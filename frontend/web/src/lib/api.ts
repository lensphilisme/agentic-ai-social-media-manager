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

export async function getSessionUser(): Promise<SessionUser> { return sessionUser(); }

async function sessionUser(): Promise<SessionUser> {
  if (!currentUser) {
    currentUser = (async () => {
      for (let attempt = 0; ; attempt++) {
        const res = await fetch("/api/backend/auth/me", { credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(15000) });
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


/** Plain-language error from an API response — never raw JSON/paths. */
export function friendlyApiError(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown };
    const detail = parsed?.detail;
    if (typeof detail === "string" && detail.trim() && detail.length <= 240 && !/[\n<{]/.test(detail)) {
      return detail.trim();
    }
    if (Array.isArray(detail)) {
      const first = detail.find((d) => d && typeof d === "object" && typeof (d as { msg?: unknown }).msg === "string") as { msg: string } | undefined;
      if (first) return first.msg.replace(/^Value error,\s*/i, "");
    }
    if (detail && typeof detail === "object") {
      const rec = detail as Record<string, unknown>;
      if (Array.isArray(rec.reasons) && rec.reasons.length) {
        const score = typeof rec.score === "number" ? `Quality score: ${rec.score}/100. ` : "";
        return score + rec.reasons.map(String).join(" ");
      }
    }
  } catch { /* not JSON — fall through to the status message */ }
  if (status === 401 || status === 403) return "Sign in required, or you do not have access to that.";
  if (status === 404) return "That could not be found — it may have been removed.";
  if (status === 409) return "That changed while you were working. Refresh and try again.";
  if (status === 422) return "Some details were not valid. Check the form and try again.";
  if (status >= 500) return "Something went wrong on our side. Try again in a moment.";
  return "That request could not be completed. Try again.";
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
    // Every request times out instead of hanging forever. Writes (incl.
    // synchronous generation) are NEVER auto-retried — a timed-out or
    // 429'd POST may already have run server-side, and re-submitting
    // would duplicate the generation/post. Only idempotent GETs retry.
    const timeout = AbortSignal.timeout(method === "GET" ? 30000 : 120000);
    const signal = init?.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
    const res = await fetch(`/api/backend${url.pathname}${url.search}`, {
      ...init, signal, credentials: "same-origin", cache: "no-store",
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
    throw new Error(friendlyApiError(res.status, text));
  }
}

export const apiGetJson = <T>(path: string, init?: RequestInit) => request<T>(path, init);
export const apiPostJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "POST", ...init }, body);
export const apiPatchJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "PATCH", ...init }, body);
export const apiPutJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "PUT", ...init }, body);
export const apiDeleteJson = <T>(path: string, init?: RequestInit) => request<T>(path, { method: "DELETE", ...init });
