import "server-only";
import { cache } from "react";
import { cookies } from "next/headers";
import { friendlyApiError, type SessionUser } from "./api";
import { gatewayHeaders } from "./gateway";

export function apiBaseUrl() {
  return process.env.NEXT_PUBLIC_API_BASE_URL || "/api/backend";
}

function internalBase() {
  const publicBase = process.env.NEXT_PUBLIC_API_BASE_URL || "";
  return process.env.API_BASE_URL || (/^https?:\/\//.test(publicBase) ? publicBase : "http://localhost:8000");
}

const cookieHeader = async () => (await cookies()).toString();

/** Selected team workspace (mirrored to a cookie by setWorkspaceOwnerId
 * in lib/api.ts). Null = own workspace. The backend membership-checks
 * the header on every request, so a stale/forged cookie only 403s. */
async function workspaceOwnerId(): Promise<number | null> {
  const raw = (await cookies()).get("agentic-workspace-owner-id")?.value;
  const id = raw ? Number(raw) : NaN;
  return Number.isInteger(id) && id > 0 ? id : null;
}
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Null means "definitely signed out" (401/403) — the panel layout
 * redirects to /login on null, so a transient 429/5xx must never land
 * here: it read as a random logout in the 2026-12-12 mobile audit.
 * Transient failures retry with backoff, then throw so the error
 * boundary (with its Try again button) shows instead of /login.
 */
export const currentSessionUser = cache(async (): Promise<SessionUser | null> => {
  const cookie = await cookieHeader();
  for (let attempt = 0; ; attempt++) {
    const res = await fetch(`${internalBase()}/auth/me`, { headers: { Cookie: cookie, ...gatewayHeaders('GET', '/auth/me') }, cache: "no-store", signal: AbortSignal.timeout(15000) });
    if (res.ok) return res.json() as Promise<SessionUser>;
    if (res.status === 401 || res.status === 403) return null;
    if (attempt >= 2) throw new Error(`Session check failed (${res.status})`);
    await sleep(attempt === 0 ? 600 : 1500);
  }
});

async function request<T>(path: string, init?: RequestInit, body?: unknown): Promise<T> {
  const base = new URL(internalBase());
  const url = new URL(path.startsWith("/") ? path : `/${path}`, base);
  if (url.origin !== base.origin) throw new Error("Invalid API destination");
  if (url.searchParams.has("user_id") || (body && typeof body === "object" && "user_id" in body)) {
    const user = await currentSessionUser();
    if (!user) throw new Error("Sign in required");
    const effectiveId = (await workspaceOwnerId()) ?? user.id;
    if (url.searchParams.has("user_id")) url.searchParams.set("user_id", String(effectiveId));
    if (body && typeof body === "object" && "user_id" in body) body = { ...body, user_id: effectiveId };
  }
  const cookie = await cookieHeader();
  const method = (init?.method || "GET").toUpperCase();
  for (let attempt = 0; ; attempt++) {
    const res = await fetch(url, {
      ...init, cache: "no-store",
      signal: AbortSignal.timeout(30000),
      headers: { "content-type": "application/json", Cookie: cookie, ...((await workspaceOwnerId()) ? { "x-workspace-owner-id": String(await workspaceOwnerId()) } : {}), ...gatewayHeaders(init?.method || 'GET', decodeURIComponent(url.pathname) + url.search), ...(init?.headers || {}) },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
    if (res.ok) return res.json() as Promise<T>;
    // Server-rendered pages fan out many reads (e.g. ~49 template
    // thumbnails); a 429 there should back off, not fail the page.
    if (res.status === 429 && method === "GET" && attempt < 2) {
      await sleep(attempt === 0 ? 600 : 1500);
      continue;
    }
    throw new Error(friendlyApiError(res.status, await res.text()));
  }
}

export const apiGetJson = <T>(path: string, init?: RequestInit) => request<T>(path, init);

/**
 * Signed binary GET returning a data URI (null on any failure).
 *
 * Server components must use this — never a raw fetch to the backend:
 * production rejects unsigned requests ("Verified gateway required"),
 * so an unsigned thumbnail/preview fetch silently 403s there while
 * working locally where no gateway secret is configured.
 */
export async function apiGetDataUri(path: string, mime: string): Promise<string | null> {
  try {
    const base = new URL(internalBase());
    const url = new URL(path.startsWith("/") ? path : `/${path}`, base);
    if (url.origin !== base.origin) return null;
    const cookie = await cookieHeader();
    const res = await fetch(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(30000),
      headers: { Cookie: cookie, ...((await workspaceOwnerId()) ? { "x-workspace-owner-id": String(await workspaceOwnerId()) } : {}), ...gatewayHeaders("GET", decodeURIComponent(url.pathname) + url.search) },
    });
    if (!res.ok) return null;
    const buf = Buffer.from(await res.arrayBuffer());
    return `data:${mime};base64,${buf.toString("base64")}`;
  } catch {
    return null;
  }
}
export const apiPostJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "POST", ...init }, body);
export const apiPatchJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "PATCH", ...init }, body);
export const apiDeleteJson = <T>(path: string, init?: RequestInit) => request<T>(path, { method: "DELETE", ...init });
