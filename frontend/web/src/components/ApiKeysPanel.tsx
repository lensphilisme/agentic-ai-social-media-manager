"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiDeleteJson, apiGetJson, apiPostJson } from "@/lib/api";
import { useConfirm } from "@/components/FormKitConfirm";
import { ErrorRetry } from "@/components/Skeleton";
import { apiKeyAccessSummary, apiKeyStatus, copyText, roleDescription } from "@/lib/account-ux";
import { bool, cleanRows, droppedNote, idNum, isRec, str } from "@/lib/api-shape";

type ApiKey = {
  id: number; name: string; prefix: string; scopes: string[]; role: string;
  created_at: string | null; expires_at: string | null;
  last_used_at: string | null; revoked: boolean;
};

const input = "mt-1 min-h-11 w-full rounded-lg border border-stroke-2 bg-inset-2 px-3";
const action = "action-solid disabled:opacity-50";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 disabled:opacity-50";

/** Wave 8: scoped API keys for external automation. Shown once. */
export function ApiKeysPanel() {
  const [keys, setKeys] = useState<ApiKey[] | null>(null);
  const [dropped, setDropped] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState("");
  const [createdNote, setCreatedNote] = useState("");
  const [copied, setCopied] = useState("");
  const [query, setQuery] = useState("");
  const [formRole, setFormRole] = useState("viewer");
  const [formScopes, setFormScopes] = useState<string[]>(["read"]);
  const { ask, confirmElement } = useConfirm();

  const load = useCallback(async () => {
    try {
      const data: unknown = await apiGetJson("/account/api-keys");
      // Wave 69: whole payload wrong = honest error + Reload keys;
      // bad key rows drop + count.
      if (!isRec(data) || !Array.isArray(data.items)) {
        throw new Error("API keys could not be loaded — try again in a moment.");
      }
      const cleaned = cleanRows(data.items, (row) => {
        const id = idNum(row.id);
        if (id === null) return null;
        const when = (v: unknown) => (typeof v === "string" ? v : null);
        return {
          id, name: str(row.name, "API key", 200),
          prefix: str(row.prefix, "", 100),
          scopes: Array.isArray(row.scopes)
            ? row.scopes.filter((s): s is string => typeof s === "string")
              .map((s) => s.slice(0, 50))
            : [],
          role: str(row.role, "viewer", 50),
          created_at: when(row.created_at), expires_at: when(row.expires_at),
          last_used_at: when(row.last_used_at), revoked: bool(row.revoked),
        } satisfies ApiKey;
      }, (row) => row.id);
      setKeys(cleaned.rows);
      setDropped(cleaned.dropped);
      setError("");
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
      const result: unknown = await apiPostJson("/account/api-keys", {
        name: fields.get("name"), scopes, role: fields.get("role"),
        expires_in_days: expiry > 0 ? expiry : null,
      });
      if (!isRec(result) || typeof result.api_key !== "string" || !result.api_key) {
        throw new Error("The key may have been created but its value did not come back — reload the list and rotate it to see a new one.");
      }
      setCreated(result.api_key); setCreatedNote("");
      form.reset();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the key.");
    } finally { setBusy(false); }
  }

  function askRotate(key: ApiKey) {
    ask({
      title: `Rotate “${key.name}”?`,
      body: "A replacement key with the same name, scopes and role is created and the old key stops working immediately. Update your script with the new key shown once.",
      confirmLabel: "Rotate key", danger: true,
      onConfirm: () => void rotate(key.id),
    });
  }

  async function rotate(id: number) {
    setBusy(true); setError(""); setCreated("");
    try {
      const result: unknown = await apiPostJson(`/account/api-keys/${id}/rotate`, {});
      if (!isRec(result) || typeof result.api_key !== "string" || !result.api_key) {
        throw new Error("The key was rotated but the new value did not come back — rotate again to see a new one.");
      }
      setCreated(result.api_key);
      setCreatedNote("This is the replacement key — the old one has been revoked.");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not rotate the key.");
    } finally { setBusy(false); }
  }

  function askRevoke(key: ApiKey) {
    ask({
      title: `Revoke “${key.name}”?`,
      body: "Any script using this key stops working immediately. This cannot be undone.",
      confirmLabel: "Revoke key", danger: true,
      onConfirm: () => void revoke(key.id),
    });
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
      {confirmElement}
      <h2 id="api-keys-heading" className="text-lg font-semibold">API keys</h2>
      <p className="text-sm text-muted">
        For your own scripts and automation. Send as
        <code className="mx-1 break-all">Authorization: Bearer agk_…</code>
        or <code className="mx-1">X-Api-Key</code>. Keys act on this workspace
        with the role and scopes you pick — they can never change account
        settings, keys, webhooks, or the team. Limit: 120 requests/minute per key.
      </p>
      {error && keys !== null ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {dropped > 0 ? <p role="alert" className="text-sm text-warning">
        {droppedNote(dropped, "API key")}{" "}
        <button type="button" className="underline" onClick={() => void load()}>Try again</button></p> : null}
      {created ? (
        <div className="rounded-xl bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3 text-sm text-warning">
          <p>Copy this key now — it is shown only once and cannot be recovered.{createdNote ? ` ${createdNote}` : ""}</p>
          <code className="mt-2 block break-all rounded bg-inset-2 p-2">{created}</code>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className={secondary} onClick={() => void copyText(created).then((ok) => setCopied(ok ? "Key copied." : "Copy failed — select the key and copy it manually."))}>Copy key</button>
            <button type="button" className={secondary} onClick={() => setCreated("")}>Hide key</button>
          </div>
          {copied ? <p className="mt-2" role="status">{copied}</p> : null}
        </div>
      ) : null}
      <form onSubmit={create} className="space-y-3">
        <label className="block text-sm">Name
          <input name="name" required maxLength={120} className={input} placeholder="e.g. Zapier / my script" />
        </label>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" name="scope_read" checked={formScopes.includes("read")} onChange={(e) => setFormScopes((cur) => e.target.checked ? [...cur, "read"] : cur.filter((x) => x !== "read"))} /> Read
          </label>
          <label className="flex min-h-11 items-center gap-2">
            <input type="checkbox" name="scope_write" checked={formScopes.includes("write")} onChange={(e) => setFormScopes((cur) => e.target.checked ? [...cur, "write"] : cur.filter((x) => x !== "write"))} /> Write
          </label>
          <label className="block text-sm">Workspace role
            <select name="role" className={input} value={formRole} onChange={(e) => setFormRole(e.target.value)}>
              <option value="viewer">Viewer (read-only)</option>
              <option value="editor">Editor</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <label className="block text-sm">Expires in days (blank = never)
            <input name="expires_in_days" type="number" min={1} max={3650} className={input} />
          </label>
        </div>
        <p className="text-sm text-muted" role="status">{apiKeyAccessSummary(formRole, formScopes)} {roleDescription(formRole)}</p>
        <div className="flex flex-wrap gap-2 text-sm">
          <span className="flex min-h-11 items-center text-muted">Quick expiry:</span>
          {[["30 days", "30"], ["90 days", "90"], ["1 year", "365"], ["Never", ""]].map(([label, days]) => (
            <button key={label} type="button" className={secondary} onClick={(e) => { const f = e.currentTarget.form; const inputEl = f?.elements.namedItem("expires_in_days"); if (inputEl instanceof HTMLInputElement) inputEl.value = days; }}>{label}</button>
          ))}
        </div>
        <button disabled={busy || formScopes.length === 0} className={action}>Create API key</button>
      </form>
      {keys !== null && keys.length > 3 ? (
        <label className="block text-sm">Search keys
          <input type="search" className={input} value={query} onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape") setQuery(""); }}
            placeholder="Name, role or status… (Esc clears)" />
        </label>
      ) : null}
      {keys === null && error ? (
        // Wave 58: a failed load left "Loading keys…" up forever
        // beside the error — a dead end. Offer the retry in place.
        <ErrorRetry message={error} onRetry={() => void load()} retryLabel="Reload keys" />
      ) : keys === null ? <p className="text-sm text-muted">Loading keys…</p> : keys.length === 0 ? (
        <p className="text-sm text-muted">No API keys yet. Create one above only if another tool needs to connect — most people never need one.</p>
      ) : (
        <ul className="divide-y divide-stroke">
          {keys.filter((key) => !query.trim() || `${key.name} ${key.role} ${key.scopes.join(" ")} ${apiKeyStatus(key).label}`.toLowerCase().includes(query.trim().toLowerCase())).map((key) => (
            <li key={key.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0 text-sm">
                <p className="font-medium">{key.name} <span className="text-muted">{key.prefix}</span></p>
                <p className="text-muted">
                  {key.scopes.join(" + ")} · {key.role} · {apiKeyStatus(key).label}
                  {key.last_used_at ? ` · last used ${key.last_used_at.slice(0, 16).replace("T", " ")} UTC` : " · never used"}
                  {key.expires_at ? ` · expires ${key.expires_at.slice(0, 10)}` : ""}
                </p>
              </div>
              {!key.revoked ? (
                <span className="flex flex-wrap gap-2">
                  <button type="button" className={secondary} disabled={busy}
                    onClick={() => askRotate(key)}>Rotate</button>
                  <button type="button" className={secondary} disabled={busy}
                    onClick={() => askRevoke(key)}>Revoke</button>
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
