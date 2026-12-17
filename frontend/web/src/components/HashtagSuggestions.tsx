"use client";

import { useMemo, useState } from "react";
import { apiPostJson } from "@/lib/api";

type Suggestion = { tag: string; source: string; why: string };
type Guidance = {
  label: string; min_hashtags: number; ideal_hashtags: number;
  max_hashtags: number; caption_limit: number; note: string;
};
type SuggestResponse = {
  platform: string; guidance: Guidance; current_hashtag_count: number;
  suggestions: Suggestion[]; seo_keywords: string[]; tip: string;
  ai_used: boolean; ai_note: string | null; niche: string | null;
};

const PLATFORMS = [
  ["facebook", "Facebook"], ["instagram", "Instagram"], ["tiktok", "TikTok"],
  ["x", "X"], ["youtube", "YouTube"], ["linkedin", "LinkedIn"],
  ["threads", "Threads"],
] as const;

const SOURCE_LABEL: Record<string, string> = {
  ai: "AI", "niche-bank": "Niche bank", niche: "Niche",
  agent: "Agent", "agent-bank": "Agent bank", caption: "Caption",
};

function presentTags(caption: string): Set<string> {
  return new Set((caption.match(/#[\w]+/g) || []).map((t) => t.toLowerCase()));
}

/** Append a hashtag on its own block (or beside existing hashtags). */
export function insertHashtag(caption: string, tag: string): string {
  if (presentTags(caption).has(tag.toLowerCase())) return caption;
  const trimmed = caption.replace(/\s+$/, "");
  if (!trimmed) return tag;
  return /(^|\s)#[\w]+$/.test(trimmed) ? `${trimmed} ${tag}` : `${trimmed}\n\n${tag}`;
}

/**
 * Hashtag/SEO suggestions for a Studio caption editor: AI + niche-bank
 * based, insert-on-tap, with per-platform count guidance. Suggestions are
 * fetched on demand (one AI call), never automatically while typing.
 */
export function HashtagSuggestions({
  caption, onChange, agentId, defaultPlatform = "facebook",
}: {
  caption: string;
  onChange: (next: string) => void;
  agentId?: number | null;
  defaultPlatform?: string;
}) {
  const [platform, setPlatform] = useState(defaultPlatform);
  const [result, setResult] = useState<SuggestResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const present = useMemo(() => presentTags(caption), [caption]);
  const count = present.size;
  const guidance = result?.guidance;

  async function fetchSuggestions() {
    setBusy(true);
    setError("");
    try {
      const data = await apiPostJson<SuggestResponse>("/workspace/hashtags/suggest", {
        caption, platform, agent_id: agentId ?? null, use_ai: true,
      });
      setResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not get hashtag suggestions.");
    } finally {
      setBusy(false);
    }
  }

  const countNote = guidance
    ? count > guidance.max_hashtags
      ? `${count} hashtags — over the ${guidance.label} guide of ${guidance.min_hashtags}–${guidance.max_hashtags}. Remove a few.`
      : count >= guidance.min_hashtags
        ? `${count} hashtags — inside the ${guidance.label} guide (${guidance.min_hashtags}–${guidance.max_hashtags}, aim for ${guidance.ideal_hashtags}).`
        : `${count} hashtags — ${guidance.label} guide is ${guidance.min_hashtags}–${guidance.max_hashtags} (aim for ${guidance.ideal_hashtags}). Tap suggestions to add.`
    : `${count} hashtag${count === 1 ? "" : "s"} in this caption.`;

  return (
    <section aria-label="Hashtag and SEO suggestions" className="space-y-3 rounded-xl border border-stroke bg-inset p-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="min-w-36 flex-1 text-xs text-muted sm:max-w-48">
          Platform
          <select
            className="field mt-1 min-h-11"
            value={platform}
            onChange={(e) => { setPlatform(e.target.value); setResult(null); }}
          >
            {PLATFORMS.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="action action-primary min-h-11"
          disabled={busy || (!caption.trim() && !agentId)}
          onClick={() => void fetchSuggestions()}
        >
          {busy ? "Thinking…" : result ? "Refresh suggestions" : "Suggest hashtags & SEO"}
        </button>
      </div>
      <p className={`text-xs ${guidance && count > guidance.max_hashtags ? "text-warning" : "text-muted"}`} role="status">
        {countNote}
        {guidance ? ` Caption limit ${guidance.caption_limit.toLocaleString()} characters (${caption.length} used).` : ""}
      </p>
      {guidance ? <p className="text-xs text-muted">{guidance.note}</p> : null}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {result?.ai_note ? <p className="text-xs text-warning">{result.ai_note}</p> : null}
      {result && result.suggestions.length ? (
        <div>
          <p className="text-xs font-medium text-foreground/80">
            Tap to insert{result.niche ? ` · niche: ${result.niche}` : ""}{result.ai_used ? " · AI + niche bank" : " · niche bank"}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {result.suggestions.map((s) => {
              const added = present.has(s.tag.toLowerCase());
              return (
                <button
                  key={s.tag}
                  type="button"
                  disabled={added}
                  title={`${SOURCE_LABEL[s.source] || s.source} — ${s.why}`}
                  aria-label={added ? `${s.tag} already in caption` : `Insert ${s.tag}`}
                  onClick={() => onChange(insertHashtag(caption, s.tag))}
                  className="min-h-11 rounded-full border border-stroke bg-surface px-3 py-2 text-sm hover:bg-surface-2 disabled:opacity-50"
                >
                  {s.tag}
                  <span className="ml-2 text-[11px] text-muted">{added ? "added" : SOURCE_LABEL[s.source] || s.source}</span>
                </button>
              );
            })}
          </div>
        </div>
      ) : result ? (
        <p className="text-xs text-muted">No new hashtags to suggest — the caption already carries the relevant ones.</p>
      ) : null}
      {result && result.seo_keywords.length ? (
        <div>
          <p className="text-xs font-medium text-foreground/80">SEO search phrases — tap to add to the caption</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {result.seo_keywords.map((phrase) => {
              const added = caption.toLowerCase().includes(phrase.toLowerCase());
              return (
                <button
                  key={phrase}
                  type="button"
                  disabled={added}
                  aria-label={added ? `“${phrase}” already in caption` : `Insert search phrase ${phrase}`}
                  onClick={() => onChange(caption.trim() ? `${caption.replace(/\s+$/, "")} ${phrase}` : phrase)}
                  className="min-h-11 rounded-full border border-stroke bg-inset-2 px-3 py-2 text-sm hover:bg-surface-2 disabled:opacity-50"
                >
                  {phrase}{added ? <span className="ml-2 text-[11px] text-muted">added</span> : null}
                </button>
              );
            })}
          </div>
        </div>
      ) : null}
      {result?.tip ? <p className="text-xs text-muted">Tip: {result.tip}</p> : null}
    </section>
  );
}
