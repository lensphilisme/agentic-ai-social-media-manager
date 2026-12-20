"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiDeleteJson, apiGetJson, apiPostJson } from "@/lib/api";

type ApiKey = {
  id: number; name: string; prefix: string; scopes: string[]; role: string;
  created_at: string | null; expires_at: string | null;
  last_used_at: string | null; revoked: boolean;
};

const input = "mt-1 min-h-11 w-full rounded-lg border border-stroke-2 bg-inset-2 px-3";
const action = "min-h-11 rounded-lg bg-emerald-400 px-4 font-semibold text-slate-950 disabled:opacity-50";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 disabled:opacity-50";

/** Wave 8: scoped API keys for external automation. Shown once. */
export function ApiKeysPanel() {
  const [keys, setKeys] = useState<ApiKey[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await apiGetJson<{ items: ApiKey[] }>("/account/api-keys");
      setKeys(data.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load API keys.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const scopes = ["read", "write"].filter((s) => fields.get(`scope_${s}`));
    const expiry = Number(fields.get("expires_in_days") || 0);
    setBusy(true); setError(""); setCreated("");
    try {
      const result = await apiPostJson<ApiKey & { api_key: string }>("/account/api-keys", {
        name: fields.get("name"), scopes, role: fields.get("role"),
        expires_in_days: expiry > 0 ? expiry : null,
      });
      setCreated(result.api_key);
      form.reset();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the key.");
    } finally { setBusy(false); }
  }

  async function revoke(id: number) {
    setBusy(true); setError("");
    try {
      await apiDeleteJson(`/account/api-keys/${id}`);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not revoke the key.");
    } finally { setBusy(false); }
  }

  return (
    <section className="min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6" aria-labelledby="api-keys-heading">
      <h2 id="api-keys-heading" className="text-lg font-semibold">API keys</h2>
      <p className="text-sm text-muted">
        For your own scripts and automation. Send as
        <code className="mx-1 break-all">Authorization: Bearer agk_…</code>
        or <code className="mx-1">X-Api-Key</code>. Keys act on this workspace
        with the role and scopes you pick — they can never change account
        settings, keys, webhooks, or the team. Limit: 120 requests/minute per key.
      </p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {created ? (
        <div className="rounded-xl bg-amber-400/10 p-3 text-sm text-warning">
          <p>Copy this key now — it is shown only once and cannot be recovered.</p>
          <code className="mt-2 block break-all rounded bg-inset-2 p-2">{created}</code>
          <button type="button" className={`${secondary} mt-2`} onClick={() => setCreated("")}>Hide key</button>
        </div>
      ) : null}
      <form onSubmit={create} className="space-y-3">
        <label className="block text-sm">Name
          <input name="name" required maxLength={120} className={input} placeholder="e.g. Zapier / my script" />
        </label>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" name="scope_read" defaultChecked /> Read
          </label>
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" name="scope_write" /> Write
          </label>
          <label className="block text-sm">Workspace role
            <select name="role" className={input} defaultValue="viewer">
              <option value="viewer">Viewer (read-only)</option>
              <option value="editor">Editor</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <label className="block text-sm">Expires in days (blank = never)
            <input name="expires_in_days" type="number" min={1} max={3650} className={input} />
          </label>
        </div>
        <button disabled={busy} className={action}>Create API key</button>
      </form>
      {keys === null ? <p className="text-sm text-muted">Loading keys…</p> : keys.length === 0 ? (
        <p className="text-sm text-muted">No API keys yet. Create one above only if another tool needs to connect — most people never need one.</p>
      ) : (
        <ul className="divide-y divide-stroke">
          {keys.map((key) => (
            <li key={key.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0 text-sm">
                <p className="font-medium">{key.name} <span className="text-muted">{key.prefix}</span></p>
                <p className="text-muted">
                  {key.scopes.join(" + ")} · {key.role}
                  {key.revoked ? " · revoked" : ""}
                  {key.last_used_at ? ` · last used ${key.last_used_at.slice(0, 16).replace("T", " ")} UTC` : " · never used"}
                  {key.expires_at ? ` · expires ${key.expires_at.slice(0, 10)}` : ""}
                </p>
              </div>
              {!key.revoked ? (
                <button type="button" className={secondary} disabled={busy}
                  onClick={() => void revoke(key.id)}>Revoke</button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
