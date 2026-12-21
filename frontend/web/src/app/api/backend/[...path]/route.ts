import { NextRequest } from "next/server";
import { gatewayHeaders } from "@/lib/gateway";

// AI generation through the Muse gateway may legitimately take minutes.
// Keep the proxy budget above the backend gateway timeout (240s) so a
// slow-but-working generation is not killed here at 120s.
export const maxDuration = 300;

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  if (path.some((p) => p === "." || p === ".." || p.includes("\\") || p.includes("/"))) return new Response("Invalid path", { status: 400 });
  if (!["GET", "HEAD", "OPTIONS"].includes(request.method)) {
    const origin = request.headers.get("origin");
    let matchesHost = !origin;
    if (origin) {
      try {
        const source = new URL(origin);
        // Next may reconstruct nextUrl with its internal bind hostname. The
        // HTTP Host header retains the origin the browser actually addressed.
        matchesHost = ["http:", "https:"].includes(source.protocol) && source.host === request.headers.get("host")?.toLowerCase();
      } catch { matchesHost = false; }
    }
    if (request.headers.get("sec-fetch-site") === "cross-site" || !matchesHost) {
      return new Response("Origin is not allowed", { status: 403 });
    }
  }
  const publicBase = process.env.NEXT_PUBLIC_API_BASE_URL || "";
  const base = process.env.API_BASE_URL || (/^https?:\/\//.test(publicBase) ? publicBase : "http://localhost:8000");
  const target = `${base.replace(/\/$/, "")}/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;
  const headers = new Headers();
  for (const name of ["content-type", "cookie", "authorization", "origin", "sec-fetch-site"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  // Configure this header only when the HTTPS gateway overwrites it and the
  // Next server cannot be reached directly. Never trust arbitrary XFF values.
  // The same name must be set on the backend (production startup validates
  // it there). Only a single well-formed IP is accepted as the client
  // identity: a chain ("1.2.3.4, 5.6.7.8"), junk, or an over-long value
  // falls back to the shared "gateway" bucket instead of minting a fresh
  // rate-limit identity per caller-supplied string.
  // Team workspace selection: forward only a well-formed owner id; the
  // backend membership-checks it (403 for non-members). Without this
  // the header was dropped here and editors silently acted on their
  // own empty workspace.
  const workspaceOwner = request.headers.get("x-workspace-owner-id")?.trim() || "";
  if (/^[1-9]\d{0,18}$/.test(workspaceOwner)) headers.set("x-workspace-owner-id", workspaceOwner);
  const trustedHeader = process.env.TRUSTED_CLIENT_IP_HEADER?.trim().toLowerCase();
  const rawClient = trustedHeader && /^[a-z0-9][a-z0-9-]{0,63}$/.test(trustedHeader)
    ? request.headers.get(trustedHeader)?.trim() || ""
    : "";
  const isIpv4 = /^(\d{1,3}\.){3}\d{1,3}$/.test(rawClient)
    && rawClient.split(".").every((part) => Number(part) <= 255);
  const isIpv6 = rawClient.length <= 45 && rawClient.includes(":")
    && /^[0-9a-fA-F:]+$/.test(rawClient) && !rawClient.includes(":::");
  const client = isIpv4 || isIpv6 ? rawClient : "gateway";
  const targetUrl = new URL(target);
  const signedPath = decodeURIComponent(targetUrl.pathname) + targetUrl.search;
  // Wave 22 HMAC v2 binds sha256(body): read the (bounded) body
  // BEFORE signing, and sign the exact bytes forwarded below.
  let body: ArrayBuffer | undefined;
  if (!["GET", "HEAD"].includes(request.method)) {
    const length = Number(request.headers.get("content-length") || 0);
    if (length > 16 * 1024 * 1024) return new Response("Payload too large", { status: 413 });
    const reader = request.body?.getReader();
    const chunks: Uint8Array[] = [];
    let total = 0;
    if (reader) {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        total += value.byteLength;
        if (total > 16 * 1024 * 1024) {
          await reader.cancel();
          return new Response("Payload too large", { status: 413 });
        }
        chunks.push(value);
      }
    }
    const combined = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) { combined.set(chunk, offset); offset += chunk.byteLength; }
    body = combined.buffer;
  }
  for (const [name, value] of Object.entries(gatewayHeaders(request.method, signedPath, client, body ?? null))) headers.set(name, value);
  let upstream: Response;
  try {
    upstream = await fetch(target, { method: request.method, headers, body, cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(280000) });
  } catch {
    return Response.json({ detail: "The request timed out before the backend answered. Your text was not changed — try again." }, { status: 503 });
  }
  const outgoing = new Headers({ "Cache-Control": "no-store" });
  for (const name of ["content-type", "set-cookie", "content-disposition", "retry-after", "content-security-policy"]) {
    const value = upstream.headers.get(name);
    if (value) outgoing.set(name, value);
  }
  return new Response(upstream.body, { status: upstream.status, headers: outgoing });
}

export { proxy as GET, proxy as HEAD, proxy as POST, proxy as PATCH, proxy as DELETE, proxy as PUT };
