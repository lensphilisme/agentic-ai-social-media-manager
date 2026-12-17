"use client";

import { useCallback, useEffect, useState } from "react";
import { apiDeleteJson, apiGetJson, apiPostJson, apiPutJson } from "@/lib/api";

type ProviderId = "env" | "muse" | "gemini" | "groq" | "openai" | "anthropic";

type AiSettings = {
  provider: ProviderId;
  has_saved_key: boolean;
  saved_key_masked: string | null;
  saved_key_provider: ProviderId | null;
  saved_key_active: boolean;
  env_provider: string;
  env_keys_configured: Record<string, boolean>;
  updated_at: string | null;
};

type TestResult = { ok: boolean; provider: string; detail: string; latency_ms?: number | null };

const PROVIDERS: { id: ProviderId; label: string; blurb: string; keyUrl?: string; keyUrlLabel?: string }[] = [
  { id: "env", label: "Server default", blurb: "Use whatever the server is configured with. Nothing to set up." },
  { id: "muse", label: "Muse gateway", blurb: "Your personal Muse agent answers generation requests. No API key needed." },
  {
    id: "gemini", label: "Gemini (free key)", blurb: "Google AI Studio has a free tier — good default if you bring your own key.",
    keyUrl: "https://aistudio.google.com/apikey", keyUrlLabel: "Get a free Gemini key at Google AI Studio",
  },
  {
    id: "groq", label: "Groq (free key)", blurb: "Very fast open models with a free tier and no card required.",
    keyUrl: "https://console.groq.com/keys", keyUrlLabel: "Get a free Groq key at console.groq.com",
  },
  {
    id: "openai", label: "OpenAI", blurb: "Paid API key from your OpenAI account.",
    keyUrl: "https://platform.openai.com/api-keys", keyUrlLabel: "Get an OpenAI key",
  },
  {
    id: "anthropic", label: "Anthropic", blurb: "Paid Claude API key from your Anthropic account.",
    keyUrl: "https://console.anthropic.com/settings/keys", keyUrlLabel: "Get an Anthropic key",
  },
];

const KEY_PROVIDERS: ProviderId[] = ["gemini", "groq", "openai", "anthropic"];
const labelOf = (id: string) => PROVIDERS.find((p) => p.id === id)?.label ?? id;

const input = "mt-2 min-h-11 w-full min-w-0 rounded-lg border border-stroke-2 bg-inset-2 px-3 text-foreground";
const primary = "min-h-11 rounded-lg border border-stroke-2 bg-surface-3 px-4 font-semibold text-foreground disabled:opacity-50";
const secondary = "min-h-11 rounded-lg border border-stroke-2 px-4 text-foreground disabled:opacity-50";
const card = "min-w-0 space-y-4 rounded-2xl border border-stroke bg-surface p-4 sm:p-6";

function displayError(error: unknown) {
  if (error instanceof Error) {
    const start = error.message.indexOf("{");
    if (start >= 0) {
      try {
        const body: { detail?: unknown } = JSON.parse(error.message.slice(start));
        if (typeof body.detail === "string") return body.detail;
      } catch { /* fall through */ }
    }
  }
  return "The request failed. Check your inputs and try again.";
}

export function AiSettingsPanel() {
  const [settings, setSettings] = useState<AiSettings | null>(null);
  const [provider, setProvider] = useState<ProviderId>("env");
  const [apiKey, setApiKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<"save" | "test" | "clear" | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const load = useCallback(async () => {
    const value = await apiGetJson<AiSettings>("/account/ai-settings");
    setSettings(value);
    setProvider(value.provider);
    return value;
  }, []);

  useEffect(() => {
    let mounted = true;
    load()
      .catch((err) => { if (mounted) setError(displayError(err)); })
      .finally(() => { if (mounted) setLoading(false); });
    return () => { mounted = false; };
  }, [load]);

  async function run(kind: "save" | "test" | "clear", work: () => Promise<void>) {
    setBusy(kind);
    setError("");
    setNotice("");
    try {
      await work();
    } catch (err) {
      setError(displayError(err));
    } finally {
      setBusy(null);
    }
  }

  const save = () => void run("save", async () => {
    const typed = apiKey.trim();
    const value = await apiPutJson<AiSettings>("/account/ai-settings", {
      provider,
      ...(typed ? { api_key: typed } : {}),
    });
    setSettings(value);
    setProvider(value.provider);
    setApiKey("");
    setTestResult(null);
    setNotice(
      value.provider === "env"
        ? "Saved. Your agents will use the server default AI provider."
        : `Saved. Your agents will use ${labelOf(value.provider)}${value.saved_key_active ? " with your saved key" : ""}.`,
    );
  });

  const test = () => void run("test", async () => {
    const typed = apiKey.trim();
    const result = await apiPostJson<TestResult>("/account/ai-settings/test", {
      provider,
      ...(typed ? { api_key: typed } : {}),
    });
    setTestResult(result);
  });

  const clearKey = () => void run("clear", async () => {
    const value = await apiDeleteJson<AiSettings>("/account/ai-settings/key");
    setSettings(value);
    setApiKey("");
    setTestResult(null);
    setNotice("Saved key cleared. Generation falls back to the server configuration for the selected provider.");
  });

  if (loading) {
    return <section className={card} aria-busy="true"><p role="status" className="text-sm text-muted">Loading AI provider settings…</p></section>;
  }
  if (!settings) {
    return (
      <section className={card}>
        <h2 className="text-lg font-semibold">AI provider</h2>
        {error && <p className="rounded-lg bg-rose-400/10 p-3 text-sm text-danger" role="alert">{error}</p>}
        <button type="button" className={secondary} onClick={() => { setLoading(true); setError(""); void load().catch((err) => setError(displayError(err))).finally(() => setLoading(false)); }}>
          Retry
        </button>
      </section>
    );
  }

  const selected = PROVIDERS.find((p) => p.id === provider) ?? PROVIDERS[0];
  const needsKey = KEY_PROVIDERS.includes(provider);
  const savedForSelected = settings.has_saved_key && settings.saved_key_provider === provider;

  return (
    <section className={card} aria-labelledby="ai-provider-heading">
      <div className="min-w-0">
        <h2 id="ai-provider-heading" className="text-lg font-semibold">AI provider</h2>
        <p className="mt-1 text-sm text-muted">
          Choose which AI writes your agents&apos; content, including carousel AI write and rewrite.
          Your own key is stored encrypted, is only ever shown masked, and overrides the server default
          (currently {labelOf(settings.env_provider)}).
        </p>
      </div>

      {notice && <p className="rounded-lg bg-emerald-400/10 p-3 text-sm text-success" role="status">{notice}</p>}
      {error && <p className="rounded-lg bg-rose-400/10 p-3 text-sm text-danger" role="alert">{error}</p>}

      <label className="block min-w-0 text-sm">
        Provider
        <select
          className={input}
          value={provider}
          disabled={busy !== null}
          onChange={(event) => { setProvider(event.target.value as ProviderId); setTestResult(null); }}
        >
          {PROVIDERS.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </label>
      <p className="text-sm text-muted">{selected.blurb}</p>
      {selected.keyUrl && (
        <p className="text-sm">
          <a href={selected.keyUrl} target="_blank" rel="noreferrer" className="break-words text-success underline underline-offset-2">
            {selected.keyUrlLabel}
          </a>
          <span className="text-muted"> — create a key there, then paste it below. Free tiers have daily limits; if you hit one, generation pauses until it resets.</span>
        </p>
      )}

      {needsKey ? (
        <div className="min-w-0">
          <label className="block min-w-0 text-sm">
            {labelOf(provider)} API key
            <input
              className={input}
              type="password"
              autoComplete="off"
              autoCapitalize="off"
              autoCorrect="off"
              spellCheck={false}
              value={apiKey}
              disabled={busy !== null}
              onChange={(event) => setApiKey(event.target.value)}
              placeholder={savedForSelected ? `Saved: ${settings.saved_key_masked} — paste to replace` : "Paste your API key"}
            />
          </label>
          {settings.has_saved_key && !savedForSelected && (
            <p className="mt-2 break-words text-sm text-warning">
              A saved {labelOf(settings.saved_key_provider ?? "")} key ({settings.saved_key_masked}) is stored,
              but it is not used while {labelOf(provider)} is selected. Paste a {labelOf(provider)} key to replace it.
            </p>
          )}
          {savedForSelected && !apiKey && (
            <p className="mt-2 text-sm text-muted">A key is saved for {labelOf(provider)} ({settings.saved_key_masked}). Leave this blank to keep it.</p>
          )}
          {!settings.has_saved_key && settings.env_keys_configured[provider] && (
            <p className="mt-2 text-sm text-muted">No personal key saved — the server&apos;s {labelOf(provider)} key will be used until you save your own.</p>
          )}
          {!settings.has_saved_key && !settings.env_keys_configured[provider] && (
            <p className="mt-2 text-sm text-warning">No {labelOf(provider)} key is saved and the server has none either — paste one above, or generation will fail with a clear error.</p>
          )}
        </div>
      ) : (
        <p className="text-sm text-muted">
          {provider === "muse"
            ? "No key needed: requests queue to your personal Muse agent."
            : "No key needed: the server configuration decides the provider and key."}
          {settings.has_saved_key && ` Your saved ${labelOf(settings.saved_key_provider ?? "")} key (${settings.saved_key_masked}) stays stored but unused until you select that provider again.`}
        </p>
      )}

      {testResult && (
        <p
          className={`rounded-lg p-3 text-sm ${testResult.ok ? "bg-emerald-400/10 text-success" : "bg-rose-400/10 text-danger"}`}
          role="status"
        >
          {testResult.detail}
          {typeof testResult.latency_ms === "number" ? ` (${testResult.latency_ms} ms)` : ""}
        </p>
      )}

      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} disabled={busy !== null} onClick={save}>
          {busy === "save" ? "Saving…" : "Save AI settings"}
        </button>
        <button type="button" className={secondary} disabled={busy !== null} onClick={test}>
          {busy === "test" ? "Testing…" : "Test connection"}
        </button>
        {settings.has_saved_key && (
          <button type="button" className={secondary} disabled={busy !== null} onClick={clearKey}>
            {busy === "clear" ? "Clearing…" : "Clear saved key"}
          </button>
        )}
      </div>
      <p className="text-sm text-muted">
        Test connection checks the key with the provider without generating anything.
        {apiKey.trim() ? " It will test the key you just pasted, even before saving." : ""}
      </p>
    </section>
  );
}
