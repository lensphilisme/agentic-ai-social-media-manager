import "server-only";
import { createHmac, createHash, randomUUID } from "node:crypto";

/**
 * Gateway HMAC signer (Wave 22, v2 body-binding).
 *
 * v2 signs: "v2\n<stamp>\n<METHOD>\n<path>\n<identity>\n<nonce>\n<sha256(body)>"
 * so a captured signature cannot be replayed with a substituted body
 * (and the single-use nonce blocks exact replay inside the 30 s
 * freshness window). Callers MUST pass the exact body bytes they will
 * send — the proxy reads the body first, server-api signs the exact
 * JSON string it fetches with. Bodyless calls sign the empty hash.
 *
 * Rollback lever: PROXY_HMAC_VERSION=1 emits the legacy v1 signature
 * (stamp/method/path/identity, no body binding) for use against a
 * backend that predates v2. The backend accepts v1 only while its
 * GATEWAY_HMAC_REQUIRE_V2 is off (the compat window).
 */
export function gatewayHeaders(
  method: string,
  path: string,
  client = "server-render",
  body?: string | Uint8Array | ArrayBuffer | null,
): Record<string, string> {
  const secret = process.env.PROXY_SHARED_SECRET;
  if (!secret) return {};
  const stamp = String(Math.floor(Date.now() / 1000));
  const identity = createHash("sha256").update(client).digest("hex");
  const verb = method.toUpperCase();
  if (process.env.PROXY_HMAC_VERSION === "1") {
    const signature = createHmac("sha256", secret)
      .update([stamp, verb, path, identity].join("\n"))
      .digest("hex");
    return { "x-agentic-timestamp": stamp, "x-agentic-client": identity, "x-agentic-signature": signature };
  }
  const bytes =
    body == null
      ? Buffer.alloc(0)
      : typeof body === "string"
        ? Buffer.from(body, "utf8")
        : Buffer.from(body instanceof ArrayBuffer ? new Uint8Array(body) : body);
  const bodyHash = createHash("sha256").update(bytes).digest("hex");
  const nonce = randomUUID().replace(/-/g, "");
  const signature = createHmac("sha256", secret)
    .update(["v2", stamp, verb, path, identity, nonce, bodyHash].join("\n"))
    .digest("hex");
  return {
    "x-agentic-timestamp": stamp,
    "x-agentic-client": identity,
    "x-agentic-signature": signature,
    "x-agentic-signature-version": "2",
    "x-agentic-nonce": nonce,
    "x-agentic-body-sha256": bodyHash,
  };
}
