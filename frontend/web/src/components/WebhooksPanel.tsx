"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";

type Webhook = { id: number; url: string; event_types: string[]; enabled: boolean; created_at: string | null };
type Delivery = {
  id: number; endpoint_id: number; event_type: string; status: string;
  attempts: number; last_status_code: number | null; last_error: string | null;
  created_at: string | null; delivered_at: string | null;
};

const EVENTS: [string, string][] = [
  ["post.published", "Post published"],
  ["post.failed", "Post failed"],
  ["approval.needed", "Approval needed"],
  ["quota", "Daily limit warning / reached"],
];
const input = "mt-1 min-h-11 w-full rounded-lg border border-stroke-2 bg-inset-2 px-3";
const action = "min-h-11 rounded-lg bg-emerald-400 px-4 font-semibold text-slate-950 disabled:opacity-50";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 disabled:opacity-50";

/** Wave 8: outgoing webhooks. None exist until you add one. */
export function WebhooksPanel() {
  const [hooks, setHooks] = useState<Webhook[] | null>(null);
  const [deliveries, setDeliveries] = useState<Delivery[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState("");

  const load = useCallback(async () => {
    try {
      const [list, log] = await Promise.all([
        apiGetJson<{ items: Webhook[] }>("/notifications/webhooks"),
        apiGetJson<{ items: Delivery[] }>("/notifications/webhooks/deliveries?limit=20"),
      ]);
      setHooks(list.items);
      setDeliveries(log.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load webhooks.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function run(work: () => Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try { await work(); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : "The request failed."); }
    finally { setBusy(false); }
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const eventTypes = EVENTS.map(([value]) => value).filter((v) => fields.get(`event_${v}`));
    await run(async () => {
      const result = await apiPostJson<Webhook & { signing_secret: string }>("/notifications/webhooks", {
        url: fields.get("url"), event_types: eventTypes,
        enabled: Boolean(fields.get("enabled")),
      });
      setSecret(result.signing_secret);
      form.reset();
    });
  }

  return (
    <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="webhooks-heading">
      <h2 id="webhooks-heading" className="text-lg font-semibold">Webhooks</h2>
      <p className="text-sm text-muted">
        Send events to a web address you control (Slack/Discord/Zapier-style
        receivers work). Each delivery is signed:
        <code className="mx-1 break-all">X-Agentic-Signature: sha256=HMAC(secret, timestamp + &quot;.&quot; + body)</code>
        with <code className="mx-1">X-Agentic-Timestamp</code>. Failed
        deliveries retry up to 5 times with backoff. Off until you add and
        enable one; managing webhooks needs workspace admin or owner.
      </p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {secret ? (
        <div className="rounded-xl bg-amber-400/10 p-3 text-sm text-warning">
          <p>Copy this signing secret now — it is shown only once.</p>
          <code className="mt-2 block break-all rounded bg-inset-2 p-2">{secret}</code>
          <button type="button" className={`${secondary} mt-2`} onClick={() => setSecret("")}>Hide secret</button>
        </div>
      ) : null}
      <form onSubmit={create} className="space-y-3">
        <label className="block text-sm">Web address to notify (https)
          <input name="url" required type="url" maxLength={2048} className={input}
            placeholder="https://example.com/hooks/agentic" />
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
      {hooks === null ? <p className="text-sm text-muted">Loading webhooks…</p> : hooks.length === 0 ? (
        <p className="text-sm text-muted">No webhooks yet — nothing is sent anywhere. Add one above if another tool should hear about posts and problems.</p>
      ) : (
        <ul className="divide-y divide-stroke">
          {hooks.map((hook) => (
            <li key={hook.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0 text-sm">
                <p className="break-all font-medium">{hook.url}</p>
                <p className="text-muted">{hook.event_types.join(", ")} · {hook.enabled ? "enabled" : "disabled"}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={secondary} disabled={busy}
                  onClick={() => void run(async () => {
                    await apiPatchJson(`/notifications/webhooks/${hook.id}`, { enabled: !hook.enabled });
                  })}>{hook.enabled ? "Disable" : "Enable"}</button>
                <button type="button" className={secondary} disabled={busy || !hook.enabled}
                  onClick={() => void run(async () => {
                    const result = await apiPostJson<{ delivery: Delivery }>(
                      `/notifications/webhooks/${hook.id}/test`, {});
                    setNotice(`Test delivery: ${result.delivery.status}`
                      + (result.delivery.last_status_code ? ` (HTTP ${result.delivery.last_status_code})` : "")
                      + (result.delivery.last_error ? ` — ${result.delivery.last_error}` : ""));
                  })}>Send test</button>
                <button type="button" className={secondary} disabled={busy}
                  onClick={() => void run(async () => {
                    await apiDeleteJson(`/notifications/webhooks/${hook.id}`);
                  })}>Delete</button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {deliveries.length ? (
        <div>
          <h3 className="font-semibold">Recent deliveries</h3>
          <ul className="divide-y divide-stroke text-sm">
            {deliveries.map((d) => (
              <li key={d.id} className="flex flex-wrap justify-between gap-2 py-2">
                <span>{d.event_type} → webhook #{d.endpoint_id}</span>
                <span className="text-muted">
                  {d.status} · {d.attempts} attempt(s)
                  {d.last_status_code ? ` · HTTP ${d.last_status_code}` : ""}
                  {d.last_error ? ` · ${d.last_error}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
