import "server-only";
import { cache } from "react";
import { cookies } from "next/headers";
import type { SessionUser } from "./api";
import { gatewayHeaders } from "./gateway";

export function apiBaseUrl() {
  return process.env.NEXT_PUBLIC_API_BASE_URL || "/api/backend";
}

function internalBase() {
  const publicBase = process.env.NEXT_PUBLIC_API_BASE_URL || "";
  return process.env.API_BASE_URL || (/^https?:\/\//.test(publicBase) ? publicBase : "http://localhost:8000");
}

const cookieHeader = async () => (await cookies()).toString();
export const currentSessionUser = cache(async (): Promise<SessionUser | null> => {
  const cookie = await cookieHeader();
  const res = await fetch(`${internalBase()}/auth/me`, { headers: { Cookie: cookie, ...gatewayHeaders('GET', '/auth/me') }, cache: "no-store", signal: AbortSignal.timeout(15000) });
  return res.ok ? res.json() as Promise<SessionUser> : null;
});

async function request<T>(path: string, init?: RequestInit, body?: unknown): Promise<T> {
  const base = new URL(internalBase());
  const url = new URL(path.startsWith("/") ? path : `/${path}`, base);
  if (url.origin !== base.origin) throw new Error("Invalid API destination");
  if (url.searchParams.has("user_id") || (body && typeof body === "object" && "user_id" in body)) {
    const user = await currentSessionUser();
    if (!user) throw new Error("Sign in required");
    if (url.searchParams.has("user_id")) url.searchParams.set("user_id", String(user.id));
    if (body && typeof body === "object" && "user_id" in body) body = { ...body, user_id: user.id };
  }
  const cookie = await cookieHeader();
  const res = await fetch(url, {
    ...init, cache: "no-store",
    signal: AbortSignal.timeout(30000),
    headers: { "content-type": "application/json", Cookie: cookie, ...gatewayHeaders(init?.method || 'GET', decodeURIComponent(url.pathname) + url.search), ...(init?.headers || {}) },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
  return res.json() as Promise<T>;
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
      headers: { Cookie: cookie, ...gatewayHeaders("GET", decodeURIComponent(url.pathname) + url.search) },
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
