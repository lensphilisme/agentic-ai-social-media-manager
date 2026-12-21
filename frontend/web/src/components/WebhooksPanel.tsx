"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  apiDeleteJson, apiErrorStatus, apiGetJson, apiPatchJson, apiPostJson,
} from "@/lib/api";
import {
  bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str,
} from "@/lib/api-shape";
import { useConfirm } from "@/components/FormKitConfirm";
import dynamic from "next/dynamic";
import { ErrorRetry, ListSkeleton } from "@/components/Skeleton";
import type { WebhookDelivery } from "./WebhookDeliveries";

// Wave 71: delivery log lazy-loads (bottom of the notifications
// page) instead of riding in the /notifications sync chunk.
const WebhookDeliveries = dynamic(
  () => import("./WebhookDeliveries").then((m) => m.WebhookDeliveries),
  { loading: () => <ListSkeleton label="Loading delivery log…" rows={2} /> },
);
import { copyText, webhookEventLabel, webhookHealth } from "@/lib/webhook-ux";
import { deliveryStatusLabel } from "@/lib/ops-ux";

type Webhook = { id: number; url: string; event_types: string[]; enabled: boolean; created_at: string | null };
type Delivery = WebhookDelivery;

/**
 * Wave 70: webhook/delivery rows sanitised at the fetch boundary
 * (api-shape contract). A hook without a usable id/url, a delivery
 * with an object status/error, a non-array event_types (`.join`
 * crash) drop + count; whole payload wrong shape = honest error.
 */
function cleanWebhook(row: Record<string, unknown>): Webhook | null {
  const id = idNum(row.id);
  const url = str(row.url, "", 2048);
  if (id === null || !url) return null;
  return {
    id, url,
    event_types: Array.isArray(row.event_types)
      ? row.event_types.filter((e): e is string => typeof e === "string").slice(0, 20)
      : [],
    enabled: bool(row.enabled),
    created_at: typeof row.created_at === "string" ? row.created_at.slice(0, 100) : null,
  };
}

function cleanDelivery(row: Record<string, unknown>): Delivery | null {
  const id = idNum(row.id);
  if (id === null) return null;
  const optStr = (v: unknown, max: number) =>
    typeof v === "string" && v ? v.slice(0, max) : null;
  return {
    id,
    endpoint_id: idNum(row.endpoint_id) ?? 0,
    event_type: str(row.event_type, "event", 100),
    status: str(row.status, "unknown", 50),
    attempts: Math.max(0, Math.floor(num(row.attempts))),
    last_status_code: numOrNull(row.last_status_code),
    last_error: optStr(row.last_error, 1000),
    created_at: optStr(row.created_at, 100),
    delivered_at: optStr(row.delivered_at, 100),
    event_id: optStr(row.event_id, 200) ?? undefined,
    next_attempt_at: optStr(row.next_attempt_at, 100),
  };
}

const EVENTS: [string, string][] = [
  ["post.published", "Post published"],
  ["post.failed", "Post failed"],
  ["approval.needed", "Approval needed"],
  ["quota", "Daily limit warning / reached"],
];
const input = "mt-1 min-h-11 w-full rounded-lg border border-stroke-2 bg-inset-2 px-3";
const action = "action-solid disabled:opacity-50";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 disabled:opacity-50";

/** Wave 8: outgoing webhooks. None exist until you add one. */
export function WebhooksPanel() {
  const [hooks, setHooks] = useState<Webhook[] | null>(null);
  const [deliveries, setDeliveries] = useState<Delivery[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState("");
  const [copied, setCopied] = useState("");
  const [query, setQuery] = useState("");
  const [deliveryQuery, setDeliveryQuery] = useState("");
  const [debouncedDeliveryQuery, setDebouncedDeliveryQuery] = useState("");
  const [deliveryStatus, setDeliveryStatus] = useState("");
  const [deliveryTotal, setDeliveryTotal] = useState<number | null>(null);
  const [deliveryCounts, setDeliveryCounts] = useState<Record<string, number>>({});
  const [deliveryOffset, setDeliveryOffset] = useState(0);
  const [retryingId, setRetryingId] = useState<number | null>(null);
  // Wave 70: webhooks are admin/owner-only since Wave 67 — a 403 for
  // a viewer/editor member is a role fact, not a load failure.
  const [forbidden, setForbidden] = useState(false);
  const [dropped, setDropped] = useState(0);
  const [deliveryError, setDeliveryError] = useState("");
  const [url, setUrl] = useState("");
  const { ask, confirmElement } = useConfirm();

  const deliverySeq = useRef(0);
  const loadDeliveries = useCallback(async (nextOffset: number, append: boolean) => {
    const mine = ++deliverySeq.current;
    const params = new URLSearchParams({ limit: "20", offset: String(nextOffset) });
    if (deliveryStatus) params.set("status", deliveryStatus);
    if (debouncedDeliveryQuery) params.set("q", debouncedDeliveryQuery);
    const log: unknown = await apiGetJson("/notifications/webhooks/deliveries?" + params);
    if (mine !== deliverySeq.current) return; // a newer filter won
    if (!isRec(log) || !Array.isArray(log.items)) {
      throw new Error("The delivery log could not be loaded — try again in a moment.");
    }
    const cleaned = cleanRows(log.items, cleanDelivery, (d) => d.id);
    setDropped((cur) => (append ? cur + cleaned.dropped : cleaned.dropped));
    setDeliveries((current) => {
      if (!append) return cleaned.rows;
      const seen = new Set(current.map((d) => d.id));
      return [...current, ...cleaned.rows.filter((d) => !seen.has(d.id))];
    });
    const total = numOrNull(log.total);
    setDeliveryTotal(total !== null && total >= 0 ? Math.floor(total) : null);
    const counts: Record<string, number> = {};
    if (isRec(log.status_counts)) {
      for (const [k, v] of Object.entries(log.status_counts)) {
        counts[k] = Math.max(0, Math.floor(num(v)));
      }
    }
    setDeliveryCounts(counts);
    setDeliveryOffset(nextOffset);
    setDeliveryError("");
  }, [deliveryStatus, debouncedDeliveryQuery]);

  const load = useCallback(async () => {
    try {
      const list: unknown = await apiGetJson("/notifications/webhooks");
      if (!isRec(list) || !Array.isArray(list.items)) {
        throw new Error("Webhooks could not be loaded — try again in a moment.");
      }
      const cleaned = cleanRows(list.items, cleanWebhook, (h) => h.id);
      setHooks(cleaned.rows);
      setForbidden(false);
      setError("");
      // Deliveries are secondary: a bad log must not hide the hooks,
      // but a 403 there means the role changed mid-session.
      try {
        await loadDeliveries(0, false);
        setDropped((cur) => cur + cleaned.dropped);
      } catch (e) {
        if (apiErrorStatus(e) === 403) { setForbidden(true); return; }
        setDropped(cleaned.dropped);
        setDeliveryError(e instanceof Error ? e.message : "The delivery log could not be loaded.");
      }
    } catch (e) {
      if (apiErrorStatus(e) === 403) { setForbidden(true); setError(""); return; }
      setError(e instanceof Error ? e.message : "Could not load webhooks.");
    }
  }, [loadDeliveries]);

  useEffect(() => {
    const timer = window.setTimeout(
      () => setDebouncedDeliveryQuery(deliveryQuery.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [deliveryQuery]);

  async function retryDelivery(delivery: Delivery) {
    setRetryingId(delivery.id); setError(""); setNotice("");
    try {
      const raw: unknown = await apiPostJson(
        `/notifications/webhooks/deliveries/${delivery.id}/retry`, {});
      const result = isRec(raw) && isRec(raw.delivery)
        ? cleanDelivery(raw.delivery) : null;
      setNotice(result
        ? `Retry of ${webhookEventLabel(delivery.event_type)}: `
          + `${deliveryStatusLabel(result.status).toLowerCase()}`
          + (result.last_status_code ? ` (HTTP ${result.last_status_code})` : "")
          + (result.last_error ? ` — ${result.last_error}` : "")
        : "Retry sent, but its result could not be read — check the delivery log below.");
      await load();
    } catch (e) {
      if (apiErrorStatus(e) === 403) setForbidden(true);
      else setError(e instanceof Error ? e.message : "Could not retry that delivery.");
    } finally { setRetryingId(null); }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function run(work: () => Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try { await work(); await load(); }
    catch (e) {
      if (apiErrorStatus(e) === 403) setForbidden(true);
      else setError(e instanceof Error ? e.message : "The request failed.");
    }
    finally { setBusy(false); }
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const eventTypes = EVENTS.map(([value]) => value).filter((v) => fields.get(`event_${v}`));
    await run(async () => {
      const raw: unknown = await apiPostJson("/notifications/webhooks", {
        url: fields.get("url"), event_types: eventTypes,
        enabled: Boolean(fields.get("enabled")),
      });
      const secret = isRec(raw) && typeof raw.signing_secret === "string"
        ? raw.signing_secret : "";
      if (!secret) {
        // Never render a non-string secret, and never claim success
        // without it: the hook may exist but cannot be verified.
        throw new Error("The webhook may have been created, but its signing secret could not be shown. Check the list below — delete it and add it again to get a secret you can copy.");
      }
      setSecret(secret);
      form.reset(); setUrl("");
    });
  }

  if (forbidden) {
    return (
      <section className="min-w-0 space-y-3 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="webhooks-heading">
        <h2 id="webhooks-heading" className="text-lg font-semibold">Webhooks</h2>
        <p className="text-sm text-muted" role="status">
          Webhooks are managed by workspace admins and the owner, so they
          are not shown for your role. Nothing is wrong with your account —
          ask a workspace admin if a webhook needs adding or changing.
        </p>
      </section>
    );
  }

  return (
    <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="webhooks-heading">
      {confirmElement}
      <h2 id="webhooks-heading" className="text-lg font-semibold">Webhooks</h2>
      <p className="text-sm text-muted">
        Send events to a web address you control (Slack/Discord/Zapier-style
        receivers work). Each delivery is signed:
        <code className="mx-1 break-all">X-Agentic-Signature: sha256=HMAC(secret, timestamp + &quot;.&quot; + body)</code>
        with <code className="mx-1">X-Agentic-Timestamp</code>. Failed
        deliveries retry up to 5 times with backoff. Off until you add and
        enable one; managing webhooks needs workspace admin or owner.
      </p>
      {error && hooks !== null ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="status" className="text-sm text-warning">{droppedNote(dropped, "webhook record")}</p> : null}
      {secret ? (
        <div className="rounded-xl bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm text-warning">
          <p>Copy this signing secret now — it is shown only once.</p>
          <code className="mt-2 block break-all rounded bg-inset-2 p-2">{secret}</code>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className={secondary} onClick={() => void copyText(secret).then((ok) => setCopied(ok ? "Secret copied." : "Copy failed — select it and copy manually."))}>Copy secret</button>
            <button type="button" className={secondary} onClick={() => setSecret("")}>Hide secret</button>
          </div>
          {copied ? <p className="mt-2" role="status">{copied}</p> : null}
        </div>
      ) : null}
      <form onSubmit={create} className="space-y-3">
        <label className="block text-sm">Web address to notify (https)
          <input name="url" required type="url" maxLength={2048} className={input} value={url} onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.com/hooks/agentic" aria-describedby="webhook-url-help" />
          <span id="webhook-url-help" className="mt-1 block text-muted">{url && !url.startsWith("https://") ? "Must start with https:// — plain http receivers are refused." : "Use a receiver you control; deliveries are signed so it can verify they came from here."}</span>
        </label>
        <div className="flex flex-wrap gap-4 text-sm">
          {EVENTS.map(([value, label]) => (
            <label key={value} className="flex min-h-11 items-center gap-2">
              <input type="checkbox" name={`event_${value}`} defaultChecked /> {label}
            </label>
          ))}
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" name="enabled" defaultChecked /> Enable now
          </label>
        </div>
        <button disabled={busy} className={action}>Add webhook</button>
      </form>
      {hooks !== null && hooks.length > 3 ? (
        <label className="block text-sm">Search webhooks
          <input type="search" className={input} value={query} onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape") setQuery(""); }}
            placeholder="URL or event… (Esc clears)" />
        </label>
      ) : null}
      {hooks === null && error ? (
        <ErrorRetry message={error} onRetry={() => void load()} retryLabel="Reload webhooks" />
      ) : hooks === null ? <p className="text-sm text-muted">Loading webhooks…</p> : hooks.length === 0 ? (
        <p className="text-sm text-muted">No webhooks yet — nothing is sent anywhere. Add one above if another tool should hear about posts and problems.</p>
      ) : (
        <ul className="divide-y divide-stroke">
          {hooks.filter((hook) => !query.trim() || `${hook.url} ${hook.event_types.join(" ")}`.toLowerCase().includes(query.trim().toLowerCase())).map((hook) => (
            <li key={hook.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0 text-sm">
                <p className="break-all font-medium">{hook.url}</p>
                <p className="text-muted">{hook.event_types.map(webhookEventLabel).join(", ")} · {hook.enabled ? "enabled" : "disabled"}</p>
                <p className={webhookHealth(hook, deliveries).tone === "bad" ? "text-danger" : webhookHealth(hook, deliveries).tone === "ok" ? "text-success" : "text-muted"} role="status">{webhookHealth(hook, deliveries).label}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={secondary} disabled={busy}
                  onClick={() => void run(async () => {
                    await apiPatchJson(`/notifications/webhooks/${hook.id}`, { enabled: !hook.enabled });
                  })}>{hook.enabled ? "Disable" : "Enable"}</button>
                <button type="button" className={secondary} disabled={busy || !hook.enabled} title={hook.enabled ? "Send one signed test delivery now" : "Enable the webhook before sending a test"}
                  onClick={() => void run(async () => {
                    const raw: unknown = await apiPostJson(
                      `/notifications/webhooks/${hook.id}/test`, {});
                    const result = isRec(raw) && isRec(raw.delivery)
                      ? cleanDelivery(raw.delivery) : null;
                    setNotice(result
                      ? `Test delivery: ${result.status}`
                        + (result.last_status_code ? ` (HTTP ${result.last_status_code})` : "")
                        + (result.last_error ? ` — ${result.last_error}` : "")
                      : "Test sent, but its result could not be read — check the delivery log below.");
                  })}>Send test</button>
                <button type="button" className={secondary} disabled={busy}
                  onClick={() => ask({
                    title: "Delete this webhook?",
                    body: `${hook.url} will stop receiving events immediately.`,
                    confirmLabel: "Delete webhook", danger: true,
                    onConfirm: () => void run(async () => {
                      await apiDeleteJson(`/notifications/webhooks/${hook.id}`);
                    }),
                  })}>Delete</button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <WebhookDeliveries
        deliveries={deliveries}
        hookUrlById={Object.fromEntries((hooks ?? []).map((h) => [h.id, h.url]))}
        deliveryError={deliveryError}
        onReload={() => void loadDeliveries(0, false).catch((e) => {
          if (apiErrorStatus(e) === 403) setForbidden(true);
          else setDeliveryError(e instanceof Error ? e.message : "The delivery log could not be loaded.");
        })}
        deliveryQuery={deliveryQuery}
        onDeliveryQuery={setDeliveryQuery}
        deliveryStatus={deliveryStatus}
        onDeliveryStatus={setDeliveryStatus}
        deliveryCounts={deliveryCounts}
        deliveryTotal={deliveryTotal}
        debouncedDeliveryQuery={debouncedDeliveryQuery}
        busy={busy}
        retryingId={retryingId}
        onRetryDelivery={(d) => void retryDelivery(d)}
        onLoadMore={() => void loadDeliveries(deliveryOffset + 20, true)
          .catch((e) => {
            if (apiErrorStatus(e) === 403) setForbidden(true);
            else setDeliveryError(e instanceof Error ? e.message : "Could not load more deliveries.");
          })}
      />
    </section>
  );
}
