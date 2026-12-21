"use client";

import { useCallback, useEffect, useState } from "react";
import { apiDeleteJson, apiGetJson, apiPostJson, apiPutJson } from "@/lib/api";
import { GatewayHealthPanel } from "@/components/GatewayHealth";
import { providerKeyWarning } from "@/lib/account-ux";
import { bool, isRec, numOrNull, str } from "@/lib/api-shape";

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
  // Api helpers throw plain language; show it instead of a generic line.
  if (error instanceof Error && error.message.trim()) return error.message;
  return "That could not be completed. Check your inputs and try again.";
}

const PROVIDER_IDS: ProviderId[] = ["env", "muse", "gemini", "groq", "openai", "anthropic"];

/** Wave 69: whole settings payload wrong = honest error + Retry;
 * unknown provider ids fall back to the server default. */
function cleanAiSettings(raw: unknown): AiSettings {
  if (!isRec(raw)) {
    throw new Error("AI provider settings could not be loaded — try again in a moment.");
  }
  const provider = PROVIDER_IDS.includes(raw.provider as ProviderId)
    ? (raw.provider as ProviderId) : "env";
  const savedProvider = PROVIDER_IDS.includes(raw.saved_key_provider as ProviderId)
    ? (raw.saved_key_provider as ProviderId) : null;
  const envKeys: Record<string, boolean> = {};
  if (isRec(raw.env_keys_configured)) {
    for (const [k, v] of Object.entries(raw.env_keys_configured)) envKeys[k] = bool(v);
  }
  return {
    provider,
    has_saved_key: bool(raw.has_saved_key),
    saved_key_masked: typeof raw.saved_key_masked === "string"
      ? raw.saved_key_masked.slice(0, 100) : null,
    saved_key_provider: savedProvider,
    saved_key_active: bool(raw.saved_key_active),
    env_provider: str(raw.env_provider, "env", 50),
    env_keys_configured: envKeys,
    updated_at: typeof raw.updated_at === "string" ? raw.updated_at : null,
  };
}

function cleanTestResult(raw: unknown): TestResult {
  if (!isRec(raw)) {
    throw new Error("The provider test could not be confirmed — try again in a moment.");
  }
  return {
    ok: bool(raw.ok), provider: str(raw.provider, "", 50),
    detail: str(raw.detail, "The provider test finished.", 1000),
    latency_ms: numOrNull(raw.latency_ms),
  };
}

export function AiSettingsPanel() {
  const [settings, setSettings] = useState<AiSettings | null>(null);
  const [provider, setProvider] = useState<ProviderId>("env");
  const [apiKey, setApiKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<"save" | "test" | "clear" | "test-save" | null>(null);
  const [showKey, setShowKey] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const load = useCallback(async () => {
    const value = cleanAiSettings(await apiGetJson<unknown>("/account/ai-settings"));
    setSettings(value);
    setProvider(value.provider);
    return value;
  }, []);

  useEffect(() => {
    let mounted = true;
    const kickoff = window.setTimeout(() => {
      load()
        .catch((err) => { if (mounted) setError(displayError(err)); })
        .finally(() => { if (mounted) setLoading(false); });
    }, 0);
    return () => { mounted = false; window.clearTimeout(kickoff); };
  }, [load]);

  async function run(kind: "save" | "test" | "clear" | "test-save", work: () => Promise<void>) {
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
    const value = cleanAiSettings(await apiPutJson<unknown>("/account/ai-settings", {
      provider,
      ...(typed ? { api_key: typed } : {}),
    }));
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
    const result = cleanTestResult(await apiPostJson<unknown>("/account/ai-settings/test", {
      provider,
      ...(typed ? { api_key: typed } : {}),
    }));
    setTestResult(result);
  });

  // Wave 31 speed path: test first, save only if the test passes —
  // one click instead of test-wait-save, and a bad key is never saved.
  const testAndSave = () => void run("test-save", async () => {
    const typed = apiKey.trim();
    const result = cleanTestResult(await apiPostJson<unknown>("/account/ai-settings/test", {
      provider, ...(typed ? { api_key: typed } : {}),
    }));
    setTestResult(result);
    if (!result.ok) {
      setError("Test failed, so nothing was saved. Fix the key or provider and try again.");
      return;
    }
    const value = cleanAiSettings(await apiPutJson<unknown>("/account/ai-settings", {
      provider, ...(typed ? { api_key: typed } : {}),
    }));
    setSettings(value); setProvider(value.provider); setApiKey("");
    setNotice(`Test passed and saved. Your agents will use ${labelOf(value.provider)}${value.saved_key_active ? " with your saved key" : ""}.`);
  });

  const clearKey = () => void run("clear", async () => {
    const value = cleanAiSettings(await apiDeleteJson<unknown>("/account/ai-settings/key"));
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
        {error && <p className="rounded-lg bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger" role="alert">{error}</p>}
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

      {settings.updated_at ? <p className="text-sm text-muted">Last changed {settings.updated_at.slice(0, 16).replace("T", " ")} UTC · currently using {labelOf(settings.provider)}{settings.saved_key_active ? " with your saved key" : ""}.</p> : <p className="text-sm text-muted">Currently using {labelOf(settings.provider)} (never changed).</p>}
      {notice && <p className="rounded-lg bg-[color-mix(in_srgb,var(--success)_10%,transparent)] p-3 text-sm text-success" role="status">{notice}</p>}
      {error && <p className="rounded-lg bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger" role="alert">{error}</p>}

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
            {selected.keyUrlLabel} <span className="sr-only">(opens in a new tab)</span>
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
              type={showKey ? "text" : "password"}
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
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button type="button" className={secondary} disabled={!apiKey} onClick={() => setShowKey((v) => !v)} aria-pressed={showKey}>{showKey ? "Hide key" : "Show key"}</button>
            {apiKey.trim() ? <span className="text-sm text-muted">{apiKey.trim().length} characters pasted</span> : null}
          </div>
          {providerKeyWarning(provider, apiKey) ? <p className="mt-2 text-sm text-warning" role="status">{providerKeyWarning(provider, apiKey)}</p> : null}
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
          className={`rounded-lg p-3 text-sm ${testResult.ok ? "bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-success" : "bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] text-danger"}`}
          role="status"
        >
          {testResult.detail}
          {typeof testResult.latency_ms === "number" ? ` (${testResult.latency_ms} ms)` : ""}
        </p>
      )}

      {(provider !== settings.provider || apiKey.trim()) ? <p className="text-sm text-warning" role="status">Unsaved changes — agents keep using {labelOf(settings.provider)} until you save.</p> : null}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} disabled={busy !== null} onClick={testAndSave}>
          {busy === "test-save" ? "Testing, then saving…" : "Test & save"}
        </button>
        <button type="button" className={secondary} disabled={busy !== null} onClick={save}>
          {busy === "save" ? "Saving…" : "Save without testing"}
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
      <GatewayHealthPanel />
      <p className="text-sm text-muted">
        “Test &amp; save” checks the key with the provider first and only saves if it works — a bad key is never stored. Test connection alone checks without generating anything.
        {apiKey.trim() ? " It will test the key you just pasted, even before saving." : ""}
      </p>
    </section>
  );
}
