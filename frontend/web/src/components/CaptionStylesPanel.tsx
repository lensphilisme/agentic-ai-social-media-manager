"use client";

import { useEffect, useState } from "react";
import { apiGetJson, apiPatchJson } from "@/lib/api";
import { CaptionStyleEditor } from "@/components/CaptionStyleEditor";
import {
  apiErrorDetail,
  isEmptyOverride,
  type CaptionStyleEffective,
  type CaptionStyleOverride,
  type CaptionTemplateStyle,
} from "@/lib/caption-styles";

type VideoTemplate = {
  key: string;
  name: string;
  pipeline: { caption_template: string };
};

type AssTemplate = {
  key: string;
  font_file: string;
  font_name: string;
  size_ratio: number;
  primary: string | null;
  accent: string | null;
  outline: string | null;
  outline_width: number;
  all_caps: boolean;
  position: string;
};

/**
 * Per-template caption styles for one influencer — the template selector
 * plus the editor. Shared by the Templates page tab and the influencer
 * editor's Templates sub-tab.
 *
 * When `influencerId` is null the panel is preview-only: it shows the
 * template defaults with no influencer to save to. Overrides are stored
 * on the influencer (Agent.caption_styles); PATCH replaces the whole dict,
 * so every save merges with the stored raw dict.
 */
export function CaptionStylesPanel({ influencerId }: { influencerId: number | null }) {
  const [templates, setTemplates] = useState<CaptionTemplateStyle[] | null>(null);
  const [rawStyles, setRawStyles] = useState<Record<string, CaptionStyleOverride>>({});
  const [selectedKey, setSelectedKey] = useState<string>("");
  const [loadedFor, setLoadedFor] = useState<number | "preview" | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Pure data fetch — no setState here, so the effect below can call it
  // and set state only inside promise callbacks (the InfluencerForm pattern).
  async function fetchStyles(id: number | null): Promise<{
    templates: CaptionTemplateStyle[];
    rawStyles: Record<string, CaptionStyleOverride>;
  }> {
    if (id === null) {
      // Preview-only: template defaults, joined from the video templates
      // and the ASS caption templates — no influencer involved.
      const [video, ass] = await Promise.all([
        apiGetJson<{ templates: VideoTemplate[] }>("/templates/video"),
        apiGetJson<{ templates: AssTemplate[] }>("/captions/templates"),
      ]);
      const byKey = new Map(ass.templates.map((t) => [t.key, t]));
      const entries: CaptionTemplateStyle[] = video.templates
        .map((v): CaptionTemplateStyle | null => {
          const base = byKey.get(v.pipeline.caption_template);
          if (!base) return null;
          const def: CaptionStyleEffective = {
            font: base.font_name,
            font_file: base.font_file,
            size_ratio: base.size_ratio,
            fill: base.primary,
            highlight: base.accent,
            stroke: base.outline,
            stroke_width: base.outline_width,
            all_caps: base.all_caps,
            position: base.position,
          };
          return {
            key: v.key,
            name: v.name,
            caption_template: base.key,
            default: def,
            override: null,
            effective: def,
            overridden: false,
          };
        })
        .filter((t): t is CaptionTemplateStyle => t !== null);
      return { templates: entries, rawStyles: {} };
    }
    const [styles, influencer] = await Promise.all([
      apiGetJson<{ influencer_id: number; templates: CaptionTemplateStyle[] }>(
        `/influencers/${id}/caption-styles`,
      ),
      apiGetJson<{ caption_styles: Record<string, CaptionStyleOverride> }>(`/influencers/${id}`),
    ]);
    return { templates: styles.templates, rawStyles: influencer.caption_styles || {} };
  }

  useEffect(() => {
    let cancelled = false;
    fetchStyles(influencerId)
      .then(({ templates: entries, rawStyles: raw }) => {
        if (cancelled) return;
        setTemplates(entries);
        setRawStyles(raw);
        setSelectedKey((prev) => (entries.some((t) => t.key === prev) ? prev : (entries[0]?.key ?? "")));
        setError("");
        setLoadedFor(influencerId ?? "preview");
      })
      .catch((e) => {
        if (cancelled) return;
        setError(apiErrorDetail(e, "Could not load caption styles."));
        setTemplates([]);
        setLoadedFor(influencerId ?? "preview");
      });
    return () => {
      cancelled = true;
    };
  }, [influencerId, retryNonce]);

  async function patchStyles(next: Record<string, CaptionStyleOverride>) {
    if (influencerId === null) return;
    const updated = await apiPatchJson<{ caption_styles: Record<string, CaptionStyleOverride> }>(
      `/influencers/${influencerId}`,
      { caption_styles: next },
    );
    setRawStyles(updated.caption_styles || {});
    // Refresh the effective list so badges and defaults follow the save.
    const styles = await apiGetJson<{ templates: CaptionTemplateStyle[] }>(
      `/influencers/${influencerId}/caption-styles`,
    );
    setTemplates(styles.templates);
  }

  async function saveTemplate(key: string, override: CaptionStyleOverride | null) {
    setError("");
    setNotice("");
    try {
      const next = { ...rawStyles };
      if (!override || isEmptyOverride(override)) delete next[key];
      else next[key] = override;
      await patchStyles(next);
      setNotice("Caption style saved.");
    } catch (e) {
      setError(apiErrorDetail(e, "Could not save the caption style."));
      throw e;
    }
  }

  async function resetTemplate(key: string) {
    setError("");
    setNotice("");
    try {
      const next = { ...rawStyles };
      delete next[key];
      await patchStyles(next);
      setNotice("Reset to the AI default.");
    } catch (e) {
      setError(apiErrorDetail(e, "Could not reset the caption style."));
      throw e;
    }
  }

  // Loading is derived from which influencer the loaded data belongs to,
  // so switching influencers shows "Loading…" instead of stale styles.
  const loading = loadedFor !== (influencerId ?? "preview") || templates === null;

  if (loading) {
    return <p className="text-sm text-white/60">Loading caption styles…</p>;
  }

  if (!templates || !templates.length) {
    return (
      <div className="panel space-y-3">
        <p className="text-sm text-white/65">
          {error || "No video templates found — caption styles need at least one video template."}
        </p>
        <button
          type="button"
          className="action"
          onClick={() => {
            setLoadedFor(null);
            setRetryNonce((n) => n + 1);
          }}
        >
          Try again
        </button>
      </div>
    );
  }

  const selected = templates.find((t) => t.key === selectedKey) ?? templates[0];
  const isSharedDefault = selectedKey === "default";
  // The shared "default" entry has no single template default of its own:
  // show it against the first template's defaults and preview that template.
  const editorDefault = isSharedDefault ? templates[0].default : selected.default;
  const editorOverride = isSharedDefault ? (rawStyles["default"] ?? null) : selected.override;
  const editorOverridden = isSharedDefault ? !isEmptyOverride(editorOverride) : selected.overridden;
  const previewVideoTemplate = isSharedDefault ? templates[0].key : selected.key;
  const inheritedFromDefault =
    !isSharedDefault && !rawStyles[selected.key] && !isEmptyOverride(rawStyles["default"]);

  return (
    <div className="space-y-4">
      {error ? (
        <p role="alert" className="panel text-sm text-rose-200">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="panel text-sm text-emerald-100">
          {notice}
        </p>
      ) : null}
      {influencerId === null ? (
        <p className="panel text-sm text-white/65">
          Preview only — pick an influencer above to save caption styles for them.
        </p>
      ) : null}

      <label className="block text-sm">
        <span className="text-white/80">Video template</span>
        <select className="field mt-1" value={selectedKey} onChange={(e) => setSelectedKey(e.target.value)}>
          {influencerId !== null ? <option value="default">All templates — shared default</option> : null}
          {templates.map((t) => (
            <option key={t.key} value={t.key}>
              {t.name}
              {t.overridden ? " · customised" : ""}
            </option>
          ))}
        </select>
      </label>

      {isSharedDefault ? (
        <p className="text-sm text-white/60">
          This shared style applies to every template unless that template has its own style. Shown
          against the {templates[0].name} template&apos;s defaults.
        </p>
      ) : null}
      {inheritedFromDefault ? (
        <p className="text-sm text-amber-200/80">
          This template still uses the shared “All templates” style — reset that to restore this
          template&apos;s own style.
        </p>
      ) : null}

      <div className="panel">
        <CaptionStyleEditor
          key={`${influencerId ?? "preview"}:${selectedKey}:${editorOverridden ? "custom" : "default"}`}
          templateKey={selectedKey}
          templateName={isSharedDefault ? `All templates — shared default` : selected.name}
          captionTemplate={isSharedDefault ? templates[0].caption_template : selected.caption_template}
          previewVideoTemplate={previewVideoTemplate}
          defaultStyle={editorDefault}
          override={editorOverride}
          onSave={(override) => saveTemplate(selectedKey, override)}
          onReset={() => resetTemplate(selectedKey)}
          disabled={influencerId === null}
        />
      </div>
    </div>
  );
}
