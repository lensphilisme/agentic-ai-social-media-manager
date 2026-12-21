"use client";

import { useEffect, useState } from "react";
import { apiGetJson, apiPatchJson } from "@/lib/api";
import dynamic from "next/dynamic";
import { ListSkeleton } from "@/components/Skeleton";

// Wave 21: the caption editor is the heaviest component in the app;
// it loads when a style is actually opened for editing.
const CaptionStyleEditor = dynamic(
  () => import("@/components/CaptionStyleEditor").then((m) => m.CaptionStyleEditor),
  { loading: () => <ListSkeleton label="Loading caption editor…" rows={2} /> },
);
import {
  apiErrorDetail,
  cleanCaptionTemplates,
  cleanPreviewTemplates,
  cleanRawStyles,
  isEmptyOverride,
  type CaptionStyleOverride,
  type CaptionTemplateStyle,
} from "@/lib/caption-styles";
import { droppedNote, isRec } from "@/lib/api-shape";
import { SearchableSelect } from "@/components/FormKit";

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
  const [dropped, setDropped] = useState(0);

  // Pure data fetch — no setState here, so the effect below can call it
  // and set state only inside promise callbacks (the InfluencerForm pattern).
  async function fetchStyles(id: number | null): Promise<{
    templates: CaptionTemplateStyle[];
    rawStyles: Record<string, CaptionStyleOverride>;
    dropped: number;
  }> {
    // Wave 66: never trust the shape. A payload that is not the
    // documented object/array is an honest load error (retry below);
    // individual bad rows are dropped and counted, good rows show.
    const shapeError = () => new Error(
      "Caption styles came back in an unexpected shape, so nothing is shown rather than guessed. Try again in a moment.");
    if (id === null) {
      // Preview-only: template defaults, joined from the video templates
      // and the ASS caption templates — no influencer involved.
      const [video, ass] = await Promise.all([
        apiGetJson<unknown>("/templates/video"),
        apiGetJson<unknown>("/captions/templates"),
      ]);
      if (!isRec(video) || !Array.isArray(video.templates)
          || !isRec(ass) || !Array.isArray(ass.templates)) throw shapeError();
      const { rows, dropped } = cleanPreviewTemplates(video.templates, ass.templates);
      return { templates: rows, rawStyles: {}, dropped };
    }
    const [styles, influencer] = await Promise.all([
      apiGetJson<unknown>(`/influencers/${id}/caption-styles`),
      apiGetJson<unknown>(`/influencers/${id}`),
    ]);
    if (!isRec(styles) || !Array.isArray(styles.templates)) throw shapeError();
    const { rows, dropped } = cleanCaptionTemplates(styles.templates);
    return {
      templates: rows,
      rawStyles: cleanRawStyles(isRec(influencer) ? influencer.caption_styles : null),
      dropped,
    };
  }

  useEffect(() => {
    let cancelled = false;
    fetchStyles(influencerId)
      .then(({ templates: entries, rawStyles: raw, dropped: bad }) => {
        if (cancelled) return;
        setTemplates(entries);
        setRawStyles(raw);
        setDropped(bad);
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
    const updated = await apiPatchJson<unknown>(
      `/influencers/${influencerId}`,
      { caption_styles: next },
    );
    setRawStyles(cleanRawStyles(isRec(updated) ? updated.caption_styles : null));
    // Refresh the effective list so badges and defaults follow the save.
    const styles = await apiGetJson<unknown>(
      `/influencers/${influencerId}/caption-styles`,
    );
    if (isRec(styles) && Array.isArray(styles.templates)) {
      const cleaned = cleanCaptionTemplates(styles.templates);
      setTemplates(cleaned.rows);
      setDropped(cleaned.dropped);
    }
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
    return <p className="text-sm text-muted">Loading caption styles…</p>;
  }

  if (!templates || !templates.length) {
    return (
      <div className="panel space-y-3">
        <p className="text-sm text-muted">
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
      {dropped > 0 ? (
        <p role="alert" className="panel text-sm text-warning">
          {droppedNote(dropped, "caption template")}{" "}
          <button type="button" className="underline" onClick={() => {
            setLoadedFor(null);
            setRetryNonce((n) => n + 1);
          }}>Try again</button>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="panel text-sm text-danger">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="panel text-sm text-success">
          {notice}
        </p>
      ) : null}
      {influencerId === null ? (
        <p className="panel text-sm text-muted">
          Preview only — pick an influencer above to save caption styles for them.
        </p>
      ) : null}

      <SearchableSelect label="Video template" value={selectedKey}
        options={[
          ...(influencerId !== null
            ? [{ value: "default", label: "All templates — shared default" }] : []),
          ...templates.map((t) => ({
            value: t.key,
            label: `${t.name}${t.overridden ? " · customised" : ""}`,
          })),
        ]}
        onChange={setSelectedKey} />

      {isSharedDefault ? (
        <p className="text-sm text-muted">
          This shared style applies to every template unless that template has its own style. Shown
          against the {templates[0].name} template&apos;s defaults.
        </p>
      ) : null}
      {inheritedFromDefault ? (
        <p className="text-sm text-warning">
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
