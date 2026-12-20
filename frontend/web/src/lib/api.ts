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
 * fetch() rejects with browser wording ("Failed to fetch", a timeout
 * DOMException) that callers display verbatim. Translate it once, here.
 * A caller-initiated abort is rethrown untouched so unmount/filter
 * cancellation stays silent. A timed-out write may still have run on
 * the server, so say so instead of inviting a duplicate retry.
 */
export function friendlyNetworkError(cause: unknown, method = "GET"): Error {
  if (cause instanceof Error && cause.name === "AbortError") return cause;
  if (cause instanceof Error && cause.name === "TimeoutError") {
    return new Error(method === "GET"
      ? "That took too long. Check your connection and try again."
      : "That took too long and may still finish. Check Activity before trying again, so nothing is sent twice.");
  }
  return new Error("Could not reach the server. Check your connection and try again.");
}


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
        const res = await fetch("/api/backend/auth/me", { credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(15000) })
          .catch((cause: unknown) => { throw friendlyNetworkError(cause); });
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


/**
 * Backend detail strings are written for developers as often as for
 * users ("Invalid agent_id", "missing platform_post_id", "orchestrator
 * run not found"). Pass through only details that already read like
 * plain language; map the rest to a clear next step (Wave 9 copy audit).
 */
function plainDetail(detail: string): string | null {
  const text = detail.trim();
  if (!text || text.length > 240 || /[\n<{]/.test(text)) return null;
  if (/\bnot found\b/i.test(text)) {
    return "That could not be found — it may have been removed. Refresh and try again.";
  }
  if (/already replied/i.test(text)) return "That comment already has a reply.";
  // Generation timeouts/queue states (Wave 10-C): one plain wording with
  // retry guidance everywhere, whatever developer phrasing arrived.
  if (/timed out|timeout|took too long|expired before/i.test(text)) {
    return "That took too long and was stopped, so nothing was posted. Try again — if it happens twice, wait a few minutes before retrying.";
  }
  if (/queue full|too many requests are waiting|already have several requests waiting/i.test(text)) {
    return "Too many requests are waiting right now. Wait a few minutes and try again.";
  }
  if (/gateway (request )?(failed|disappeared)|temporarily unavailable/i.test(text)) {
    return "That did not finish — it may be temporarily unavailable. Nothing was posted. Try again in a few minutes.";
  }
  if (/^invalid [a-z_]+$/i.test(text) || /\bis required\b/i.test(text) && /_/.test(text)) {
    return "Some details were not valid. Check the form and try again.";
  }
  // Developer vocabulary or field names never reach the user.
  if (/orchestrator|idempoten|guardrail|reconcile|ingest|quota|webhook|payload|endpoint|traceback|sql|database|cron|gateway|comma-separated|^(status|kind|decision) must be|platform_post_id|[a-z]+_[a-z_]+|must be '|needs a [a-z_]+|True|False|API \d+|https?:\/\//i.test(text)) {
    return null;
  }
  return text;
}

function plainValidationMsg(msg: string): string {
  const text = msg.replace(/^Value error,\s*/i, "").trim();
  if (/field required/i.test(text)) return "Fill in every required field and try again.";
  if (/^input should be/i.test(text) || /valid (integer|number|boolean|list|dictionary)/i.test(text)) {
    return "Some details were not valid. Check the form and try again.";
  }
  return plainDetail(text) ?? "Some details were not valid. Check the form and try again.";
}

/** Plain-language error from an API response — never raw JSON/paths. */
export function friendlyApiError(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown };
    const detail = parsed?.detail;
    if (typeof detail === "string") {
      const plain = plainDetail(detail);
      if (plain) return plain;
    }
    if (Array.isArray(detail)) {
      const first = detail.find((d) => d && typeof d === "object" && typeof (d as { msg?: unknown }).msg === "string") as { msg: string } | undefined;
      if (first) return plainValidationMsg(first.msg);
    }
    if (detail && typeof detail === "object") {
      const rec = detail as Record<string, unknown>;
      if (Array.isArray(rec.reasons) && rec.reasons.length) {
        const score = typeof rec.score === "number" ? `Quality score: ${rec.score}/100. ` : "";
        return score + rec.reasons.map((r) => plainDetail(String(r)) ?? "It did not pass the quality check.").join(" ");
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

export const WORKSPACE_KEY = "agentic-workspace-owner-id";
export function workspaceOwnerId(): number | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(WORKSPACE_KEY);
  const id = raw ? Number(raw) : NaN;
  return Number.isInteger(id) && id > 0 ? id : null;
}
export function setWorkspaceOwnerId(id: number | null) {
  if (typeof window === "undefined") return;
  if (id) window.localStorage.setItem(WORKSPACE_KEY, String(id));
  else window.localStorage.removeItem(WORKSPACE_KEY);
  // Mirror to a cookie so server-rendered pages (server-api.ts) act on
  // the same workspace — localStorage is invisible to SSR, which made
  // team workspaces show the actor's own data on server pages.
  document.cookie = id
    ? `${WORKSPACE_KEY}=${id}; path=/; max-age=${60 * 60 * 24 * 30}; samesite=lax`
    : `${WORKSPACE_KEY}=; path=/; max-age=0; samesite=lax`;
}

async function request<T>(path: string, init?: RequestInit, body?: unknown): Promise<T> {
  const url = new URL(path.startsWith("/") ? path : `/${path}`, "http://internal");
  // Existing UI callers send a demo ID; derive actual ownership from the verified session.
  if (url.searchParams.has("user_id") || (body && typeof body === "object" && "user_id" in body)) {
    const user = await sessionUser();
    // Team workspace: act on the owner's data when one is selected.
    const effectiveId = workspaceOwnerId() ?? user.id;
    if (url.searchParams.has("user_id")) url.searchParams.set("user_id", String(effectiveId));
    if (body && typeof body === "object" && "user_id" in body) body = { ...body, user_id: effectiveId };
  }
  const method = (init?.method || "GET").toUpperCase();
  for (let attempt = 0; ; attempt++) {
    // Every request times out instead of hanging forever. Writes (incl.
    // synchronous generation) are NEVER auto-retried — a timed-out or
    // 429'd POST may already have run server-side, and re-submitting
    // would duplicate the generation/post. Only idempotent GETs retry.
    const timeout = AbortSignal.timeout(method === "GET" ? 30000 : 120000);
    const signal = init?.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
    let res: Response;
    try {
      res = await fetch(`/api/backend${url.pathname}${url.search}`, {
        ...init, signal, credentials: "same-origin", cache: "no-store",
        headers: { "content-type": "application/json",
          ...(workspaceOwnerId() ? { "x-workspace-owner-id": String(workspaceOwnerId()) } : {}),
          ...(init?.headers || {}) },
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      });
    } catch (cause) {
      if (init?.signal?.aborted) throw cause;
      throw friendlyNetworkError(cause, method);
    }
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

/** Download a file endpoint (weekly report export) with session + workspace. */
export async function apiDownload(path: string, filename: string): Promise<void> {
  const res = await fetch(`/api/backend${path}`, {
    credentials: "same-origin", cache: "no-store",
    headers: workspaceOwnerId() ? { "x-workspace-owner-id": String(workspaceOwnerId()) } : {},
  }).catch((cause: unknown) => { throw friendlyNetworkError(cause); });
  if (!res.ok) throw new Error(friendlyApiError(res.status, await res.text().catch(() => "")));
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
