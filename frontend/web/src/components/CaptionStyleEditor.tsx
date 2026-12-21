"use client";

import { useEffect, useMemo, useRef, useState, type KeyboardEvent, useId } from "react";
import { apiDeleteJson, apiGetJson, apiPostJson, getSessionUser } from "@/lib/api";
import {
  GRADIENT_DIRECTIONS,
  SAMPLE_CAPTION_TEXT,
  apiErrorDetail,
  cleanCaptionFonts,
  cleanCaptionPresets,
  cleanOverride,
  isEmptyOverride,
  isValidHex,
  normaliseHex,
  normaliseOverride,
  type CaptionFont,
  type CaptionStyleEffective,
  type CaptionStyleOverride,
  type GradientDirection,
  type GradientSpec,
} from "@/lib/caption-styles";
import { ToastStack, useToasts } from "@/components/FormKitToast";
import { droppedNote, isRec } from "@/lib/api-shape";
import { PreviewCache, matchesSearch } from "@/lib/studio-speed";

// Wave 29: preview renders are cached by exact style key across editor
// mounts — toggling a colour/preset back, or reopening the editor, is
// instant instead of a fresh POST + render. Bounded; evicted blob URLs
// are revoked (never the one on screen).
const captionPreviewCache = new PreviewCache(12);

type Draft = {
  fontFamily: string | null;
  sizeScale: number;
  fill: string;
  stroke: string;
  strokeWidth: number;
  highlight: string;
  fillGradient: GradientSpec;
  strokeGradient: GradientSpec;
};

function gradientFromOverride(
  g: GradientSpec | null | undefined,
  fallback1: string,
  fallback2: string,
): GradientSpec {
  return {
    enabled: g?.enabled === true,
    color1: isValidHex(g?.color1) ? g.color1 : fallback1,
    color2: isValidHex(g?.color2) ? g.color2 : fallback2,
    direction: GRADIENT_DIRECTIONS.some((d) => d.value === g?.direction)
      ? (g?.direction as GradientDirection) : "vertical",
  };
}

function draftFromProps(
  defaultStyle: CaptionStyleEffective,
  rawOverride: CaptionStyleOverride | null,
): Draft {
  const override = cleanOverride(rawOverride);
  const fill = override?.fill ?? (isValidHex(defaultStyle.fill) ? defaultStyle.fill : "#FFFFFF");
  const stroke = override?.stroke ?? (isValidHex(defaultStyle.stroke) ? defaultStyle.stroke : "#000000");
  const highlight = override?.highlight ?? (isValidHex(defaultStyle.highlight) ? defaultStyle.highlight : "#FFE500");
  return {
    fontFamily: override?.font_family ?? null,
    sizeScale: override?.size_scale ?? 1,
    fill,
    stroke,
    strokeWidth: override?.stroke_width ?? (Number.isFinite(defaultStyle.stroke_width) ? defaultStyle.stroke_width : 0),
    highlight,
    fillGradient: gradientFromOverride(override?.fill_gradient, fill, highlight),
    strokeGradient: gradientFromOverride(override?.stroke_gradient, stroke, "#000000"),
  };
}

/** The override the draft stands for: only fields that differ from the template default. */
function overrideFromDraft(draft: Draft, defaultStyle: CaptionStyleEffective): CaptionStyleOverride {
  const out: CaptionStyleOverride = {};
  if (draft.fontFamily) out.font_family = draft.fontFamily;
  if (draft.sizeScale !== 1) out.size_scale = draft.sizeScale;
  if (isValidHex(draft.fill) && normaliseHex(draft.fill) !== (defaultStyle.fill ? normaliseHex(defaultStyle.fill) : null)) {
    out.fill = normaliseHex(draft.fill);
  }
  if (isValidHex(draft.stroke) && normaliseHex(draft.stroke) !== (defaultStyle.stroke ? normaliseHex(defaultStyle.stroke) : null)) {
    out.stroke = normaliseHex(draft.stroke);
  }
  if (draft.strokeWidth !== defaultStyle.stroke_width) out.stroke_width = draft.strokeWidth;
  if (
    isValidHex(draft.highlight) &&
    normaliseHex(draft.highlight) !== (defaultStyle.highlight ? normaliseHex(defaultStyle.highlight) : null)
  ) {
    out.highlight = normaliseHex(draft.highlight);
  }
  const gradient = (g: GradientSpec, fallback1: string, fallback2: string): GradientSpec | undefined => {
    if (!g.enabled) return undefined;
    return {
      enabled: true,
      color1: isValidHex(g.color1) ? normaliseHex(g.color1) : fallback1,
      color2: isValidHex(g.color2) ? normaliseHex(g.color2) : fallback2,
      direction: g.direction,
    };
  };
  const fillGradient = gradient(draft.fillGradient, defaultStyle.fill ?? "#FFFFFF", defaultStyle.highlight ?? "#000000");
  if (fillGradient) out.fill_gradient = fillGradient;
  const strokeGradient = gradient(draft.strokeGradient, defaultStyle.stroke ?? "#000000", "#000000");
  if (strokeGradient) out.stroke_gradient = strokeGradient;
  return out;
}

type CaptionPreset = { id: number; name: string; override: CaptionStyleOverride };

/** The full look as an override, so a preset applies identically anywhere. */
function absoluteOverride(draft: Draft, defaultStyle: CaptionStyleEffective): CaptionStyleOverride {
  const out: CaptionStyleOverride = {
    font_family: draft.fontFamily ?? defaultStyle.font,
    size_scale: draft.sizeScale,
    fill: isValidHex(draft.fill) ? normaliseHex(draft.fill) : (defaultStyle.fill ?? "#FFFFFF"),
    stroke: isValidHex(draft.stroke) ? normaliseHex(draft.stroke) : (defaultStyle.stroke ?? "#000000"),
    stroke_width: draft.strokeWidth,
    highlight: isValidHex(draft.highlight) ? normaliseHex(draft.highlight) : (defaultStyle.highlight ?? "#FFE500"),
  };
  if (draft.fillGradient.enabled) out.fill_gradient = draft.fillGradient;
  if (draft.strokeGradient.enabled) out.stroke_gradient = draft.strokeGradient;
  return out;
}

function ColourField({
  label,
  value,
  onChange,
  disabled,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  const valid = isValidHex(value);
  const swatchValue = valid ? normaliseHex(value) : "#FFFFFF";
  return (
    <label className="block min-w-0 text-sm">
      <span className="text-foreground/70">{label}</span>
      <span className="mt-1 flex items-center gap-2">
        <input
          type="color"
          aria-label={`${label} colour picker`}
          className="h-11 w-12 shrink-0 cursor-pointer rounded-lg border border-stroke-2 bg-transparent p-1"
          value={swatchValue}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value.toUpperCase())}
        />
        <input
          className="field min-w-0 flex-1 font-mono uppercase"
          value={value}
          disabled={disabled}
          spellCheck={false}
          maxLength={7}
          aria-label={`${label} hex value`}
          onChange={(e) => onChange(e.target.value)}
          onBlur={() => {
            if (!valid) onChange(swatchValue);
          }}
        />
      </span>
      {!valid ? <span className="mt-1 block text-xs text-warning">Use a #RRGGBB colour.</span> : null}
    </label>
  );
}

function GradientFields({
  label,
  value,
  onChange,
  disabled,
}: {
  label: string;
  value: GradientSpec;
  onChange: (value: GradientSpec) => void;
  disabled?: boolean;
}) {
  return (
    <div className="space-y-3 rounded-xl border border-stroke bg-inset p-3">
      <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
        <input
          type="checkbox"
          checked={value.enabled}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, enabled: e.target.checked })}
        />
        {label}
      </label>
      {value.enabled ? (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <ColourField label="From" value={value.color1} onChange={(color1) => onChange({ ...value, color1 })} disabled={disabled} />
            <ColourField label="To" value={value.color2} onChange={(color2) => onChange({ ...value, color2 })} disabled={disabled} />
          </div>
          <label className="block text-sm">
            <span className="text-foreground/70">Direction</span>
            <select
              className="field mt-1"
              value={value.direction}
              disabled={disabled}
              onChange={(e) => onChange({ ...value, direction: e.target.value as GradientDirection })}
            >
              {GRADIENT_DIRECTIONS.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}
    </div>
  );
}

export function CaptionStyleEditor({
  templateKey,
  templateName,
  captionTemplate,
  previewVideoTemplate,
  defaultStyle,
  override,
  onSave,
  onReset,
  disabled,
}: {
  /** Key the style is saved under: a video-template key, or "default" (shared). */
  templateKey: string;
  templateName: string;
  captionTemplate: string;
  /** Video template key the preview render uses (first template when editing "default"). */
  previewVideoTemplate: string;
  defaultStyle: CaptionStyleEffective;
  override: CaptionStyleOverride | null;
  onSave: (override: CaptionStyleOverride | null) => Promise<void> | void;
  onReset: () => Promise<void> | void;
  /** Preview-only: controls are read-only and Save/Reset are hidden. */
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState<Draft>(() => draftFromProps(defaultStyle, override));
  const [fonts, setFonts] = useState<CaptionFont[]>([]);
  const [fontsError, setFontsError] = useState("");
  const [fontOpen, setFontOpen] = useState(false);
  const fontTriggerRef = useRef<HTMLButtonElement>(null);
  const fontListId = `caption-font-listbox-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const fontListRef = useRef<HTMLDivElement>(null);
  // Popup-listbox keyboard contract: opening moves focus to the selected
  // option, arrows/Home/End move, Esc closes and returns focus to the
  // trigger, picking returns focus to the trigger too.
  const closeFontList = (refocus = true) => {
    setFontOpen(false);
    if (refocus) fontTriggerRef.current?.focus();
  };
  const onFontListKeyDown = (event: KeyboardEvent) => {
    const options = Array.from(
      fontListRef.current?.querySelectorAll<HTMLButtonElement>('[role="option"]') ?? [],
    );
    const index = options.indexOf(document.activeElement as HTMLButtonElement);
    let next: number | null = null;
    if (event.key === "Escape") { event.preventDefault(); closeFontList(); return; }
    if (event.key === "ArrowDown") next = Math.min(index + 1, options.length - 1);
    else if (event.key === "ArrowUp") next = Math.max(index - 1, 0);
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = options.length - 1;
    if (next === null) return;
    event.preventDefault();
    options[next]?.focus();
  };
  useEffect(() => {
    if (!fontOpen) return;
    const selected = fontListRef.current?.querySelector<HTMLButtonElement>(
      '[role="option"][aria-selected="true"]',
    );
    (selected ?? fontListRef.current?.querySelector<HTMLButtonElement>('[role="option"]'))?.focus();
  }, [fontOpen]);
  const [newFontName, setNewFontName] = useState("");
  const [addFontBusy, setAddFontBusy] = useState(false);
  const [addFontMessage, setAddFontMessage] = useState("");
  const [addFontError, setAddFontError] = useState("");
  const [isAdmin, setIsAdmin] = useState(false);
  useEffect(() => { getSessionUser().then((u) => setIsAdmin(u.is_admin)).catch(() => setIsAdmin(false)); }, []);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(true);
  const [previewError, setPreviewError] = useState("");
  const [busy, setBusy] = useState<"save" | "reset" | "">("");
  const [saveError, setSaveError] = useState("");
  const [savedNote, setSavedNote] = useState("");
  const [presets, setPresets] = useState<CaptionPreset[]>([]);
  const [presetName, setPresetName] = useState("");
  const [presetBusy, setPresetBusy] = useState("");
  const [presetError, setPresetError] = useState("");
  const [presetNote, setPresetNote] = useState("");
  const [presetQuery, setPresetQuery] = useState("");
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();
  const previewAbort = useRef<AbortController | null>(null);
  const previewUrlRef = useRef<string | null>(null);

  const draftOverride = useMemo(() => overrideFromDraft(draft, defaultStyle), [draft, defaultStyle]);
  const dirty =
    JSON.stringify(normaliseOverride(draftOverride)) !== JSON.stringify(normaliseOverride(override));
  const hasOverride = !isEmptyOverride(override);

  // @font-face rules for every registered family, served from /public/fonts.
  // File names are URL-encoded (variable fonts carry brackets, e.g. [wdth,wght]).
  const fontFaceCss = useMemo(
    () =>
      fonts
        // Family/file come from the font registry; never let a value
        // break out of the <style> element (e.g. a family containing
        // "</style>") — skip unsafe entries and CSS-escape the rest.
        .filter((f) => /^[\w .'-]+$/.test(f.family) && /^[\w.\[\],-]+$/.test(f.file))
        .map(
          (f) =>
            `@font-face{font-family:${JSON.stringify(f.family).replace(/</g, "\\3C ")};src:url(/fonts/${encodeURIComponent(f.file)}) format('truetype');font-display:swap;}`,
        )
        .join("\n"),
    [fonts],
  );
  const chosenFontFamily = draft.fontFamily ?? defaultStyle.font;
  const sampleStyle = {
    fontFamily: `'${chosenFontFamily}', sans-serif`,
    fontSize: `${Math.round(20 * draft.sizeScale)}px`,
  };

  const [fontsDropped, setFontsDropped] = useState(0);
  const [fontsRetry, setFontsRetry] = useState(0);
  async function fetchFonts(): Promise<{ rows: CaptionFont[]; dropped: number }> {
    const data = await apiGetJson<unknown>("/captions/fonts");
    if (!isRec(data) || !Array.isArray(data.fonts)) {
      throw new Error("The font list came back in an unexpected shape. Try again in a moment.");
    }
    return cleanCaptionFonts(data.fonts);
  }

  useEffect(() => {
    let cancelled = false;
    fetchFonts()
      .then(({ rows, dropped }) => {
        if (!cancelled) {
          setFonts(rows);
          setFontsDropped(dropped);
          setFontsError("");
        }
      })
      .catch((e) => {
        if (!cancelled) setFontsError(apiErrorDetail(e, "Could not load the font list."));
      });
    return () => {
      cancelled = true;
    };
  }, [fontsRetry]);

  // Live preview: cache hit is instant; a miss POSTs, debounced 250ms.
  const previewKey = JSON.stringify({ video: previewVideoTemplate, override: draftOverride });
  useEffect(() => {
    const cached = captionPreviewCache.get(previewKey);
    if (cached) {
      previewAbort.current?.abort();
      previewUrlRef.current = cached;
      const timer = window.setTimeout(() => {
        setPreviewUrl(cached);
        setPreviewLoading(false);
        setPreviewError("");
      }, 0);
      return () => window.clearTimeout(timer);
    }
    const timer = window.setTimeout(() => {
      setPreviewLoading(true);
      setPreviewError("");
      previewAbort.current?.abort();
      const controller = new AbortController();
      previewAbort.current = controller;
      fetch("/api/backend/captions/styles/preview", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          video_template: previewVideoTemplate,
          override: draftOverride,
          text: SAMPLE_CAPTION_TEXT,
        }),
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(30000)]),
      })
        .then(async (res) => {
          if (!res.ok) {
            const text = await res.text().catch(() => "");
            let detail = `Preview failed (${res.status}).`;
            try {
              const parsed = JSON.parse(text) as { detail?: unknown };
              if (typeof parsed.detail === "string") detail = parsed.detail;
            } catch {
              /* Keep the fallback. */
            }
            throw new Error(detail);
          }
          return res.blob();
        })
        .then((blob) => {
          const next = URL.createObjectURL(blob);
          for (const evicted of captionPreviewCache.set(previewKey, next)) {
            if (evicted !== next && evicted !== previewUrlRef.current) URL.revokeObjectURL(evicted);
          }
          previewUrlRef.current = next;
          setPreviewUrl(next);
          setPreviewLoading(false);
        })
        .catch((e: unknown) => {
          if (e instanceof DOMException && e.name === "AbortError") return;
          setPreviewError(e instanceof Error ? e.message : "Preview failed.");
          setPreviewLoading(false);
        });
    }, 250);
    return () => {
      window.clearTimeout(timer);
      previewAbort.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewKey]);

  // No revoke on unmount: the module cache owns preview URLs so the
  // next mount can reuse them; eviction revokes.

  async function addFont() {
    const name = newFontName.trim();
    if (!name) return;
    setAddFontBusy(true);
    setAddFontError("");
    setAddFontMessage("");
    try {
      const data = await apiPostJson<unknown>("/captions/fonts", { name });
      const family = isRec(data) && isRec(data.font) && typeof data.font.family === "string"
        ? data.font.family.slice(0, 120) : "";
      if (!family) throw new Error("The font was added but its name came back unreadable — reopen the font list to check.");
      setNewFontName("");
      setAddFontMessage(`Added ${family} — now in the font list.`);
      const refreshed = await fetchFonts();
      setFonts(refreshed.rows);
      setFontsDropped(refreshed.dropped);
      setDraft((d) => ({ ...d, fontFamily: family }));
    } catch (e) {
      setAddFontError(apiErrorDetail(e, "Could not add that font."));
    } finally {
      setAddFontBusy(false);
    }
  }

  const [presetsDropped, setPresetsDropped] = useState(0);
  const [presetsRetry, setPresetsRetry] = useState(0);
  useEffect(() => {
    let cancelled = false;
    apiGetJson<unknown>("/captions/presets")
      .then((data) => {
        if (cancelled) return;
        if (!isRec(data) || !Array.isArray(data.presets)) {
          setPresetError("Your caption presets came back in an unexpected shape, so none are shown. Try again in a moment.");
          return;
        }
        const cleaned = cleanCaptionPresets(data.presets);
        setPresets(cleaned.rows);
        setPresetsDropped(cleaned.dropped);
        setPresetError("");
      })
      .catch((e) => {
        if (!cancelled) setPresetError(apiErrorDetail(e, "Could not load your caption presets."));
      });
    return () => { cancelled = true; };
  }, [presetsRetry]);

  async function savePreset() {
    const name = presetName.trim();
    if (!name) return;
    setPresetBusy("save");
    setPresetError("");
    setPresetNote("");
    try {
      const data = await apiPostJson<unknown>("/captions/presets", {
        name, override: absoluteOverride(draft, defaultStyle),
      });
      const saved = isRec(data) ? cleanCaptionPresets([data.preset]).rows[0] : undefined;
      if (!saved) throw new Error("The preset was saved but came back unreadable — reload to see it in the list.");
      setPresets((cur) => [saved, ...cur.filter((row) => row.id !== saved.id)]);
      setPresetName("");
      setPresetNote(`Preset “${saved.name}” saved. Apply it on any template or influencer.`);
    } catch (e) {
      setPresetError(apiErrorDetail(e, "Could not save that preset."));
    } finally {
      setPresetBusy("");
    }
  }

  function applyPreset(preset: CaptionPreset) {
    setPresetError("");
    setSavedNote("");
    setDraft(draftFromProps(defaultStyle, preset.override));
    setPresetNote(
      disabled
        ? `Preset “${preset.name}” applied to the preview. Pick an influencer to save it as their style.`
        : `Preset “${preset.name}” applied — press Save style to keep it for this influencer.`);
  }

  function deletePreset(preset: CaptionPreset) {
    // Wave 17: no confirm dialog — remove now, DELETE commits when the
    // toast expires; Undo restores the row and cancels the commit.
    const index = presets.findIndex((row) => row.id === preset.id);
    setPresetError("");
    setPresetNote("");
    setPresets((cur) => cur.filter((row) => row.id !== preset.id));
    undoable(
      `Preset “${preset.name}” deleted.`,
      () => {
        void apiDeleteJson(`/captions/presets/${preset.id}`).catch((e) => {
          setPresets((cur) => {
            const next = [...cur];
            next.splice(Math.min(index, next.length), 0, preset);
            return next;
          });
          setPresetError(apiErrorDetail(e, "Could not delete that preset."));
        });
      },
      () => setPresets((cur) => {
        const next = [...cur];
        next.splice(Math.min(index, next.length), 0, preset);
        return next;
      }),
    );
  }

  async function save() {
    setSaveError("");
    setSavedNote("");
    setBusy("save");
    try {
      await onSave(isEmptyOverride(draftOverride) ? null : draftOverride);
      setSavedNote("Saved.");
    } catch (e) {
      setSaveError(apiErrorDetail(e, "Could not save the caption style."));
    } finally {
      setBusy("");
    }
  }

  async function reset() {
    setSaveError("");
    setSavedNote("");
    setBusy("reset");
    try {
      await onReset();
      setDraft(draftFromProps(defaultStyle, null));
      setSavedNote("Reset to the AI default.");
    } catch (e) {
      setSaveError(apiErrorDetail(e, "Could not reset the caption style."));
    } finally {
      setBusy("");
    }
  }

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setSavedNote("");
    setDraft((d) => ({ ...d, [key]: value }));
  };

  return (
    <div className="space-y-5" data-template-key={templateKey}>
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
      <style dangerouslySetInnerHTML={{ __html: fontFaceCss }} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{templateName}</h3>
        <span className="flex gap-2">
          {hasOverride ? (
            <span className="status-pill">Customised</span>
          ) : (
            <span className="status-pill">AI default</span>
          )}
          <span className="status-pill font-mono">{captionTemplate}</span>
        </span>
      </div>
      <p className="text-sm text-muted">
        Template default: {defaultStyle.font}
        {defaultStyle.all_caps ? ", all caps" : ""} · fill {defaultStyle.fill ?? "—"} · stroke{" "}
        {defaultStyle.stroke ?? "—"} {defaultStyle.stroke_width}px · highlight{" "}
        {defaultStyle.highlight ?? "—"}. Your choice overrides the AI default for the fields you change.
      </p>

      <section aria-label="Caption style presets" className="space-y-3 rounded-xl border border-stroke bg-inset p-3">
        <div>
          <h4 className="text-sm font-medium text-foreground/85">My presets</h4>
          <p className="mt-0.5 text-xs text-muted">
            Save this look under a name and apply it to any template or influencer.
          </p>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <label className="min-w-0 flex-1 text-sm">
            <span className="sr-only">Preset name</span>
            <input
              className="field min-h-11"
              value={presetName}
              maxLength={80}
              placeholder="Preset name, e.g. Bold yellow pop"
              onChange={(e) => setPresetName(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void savePreset(); } }}
            />
          </label>
          <button
            type="button"
            className="action min-h-11 shrink-0"
            disabled={!presetName.trim() || presetBusy !== ""}
            onClick={() => void savePreset()}
          >
            {presetBusy === "save" ? "Saving preset…" : "Save as preset"}
          </button>
        </div>
        {presets.length > 6 ? (
          <div>
            <label className="sr-only" htmlFor="caption-preset-search">Search presets</label>
            <input id="caption-preset-search" type="search" value={presetQuery}
              onChange={(e) => setPresetQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") setPresetQuery(""); }}
              placeholder={`Search ${presets.length} presets…`}
              className="field min-h-11" />
          </div>
        ) : null}
        {presets.length && presetQuery && !presets.some((preset) => matchesSearch(presetQuery, [preset.name])) ? (
          <p className="text-xs text-muted" role="status">No preset matches “{presetQuery}”.{" "}
            <button type="button" className="underline" onClick={() => setPresetQuery("")}>Show all {presets.length}</button>
          </p>
        ) : null}
        {presets.length ? (
          <ul className="flex flex-wrap gap-2">
            {presets.filter((preset) => matchesSearch(presetQuery, [preset.name])).map((preset) => (
              <li key={preset.id} className="flex overflow-hidden rounded-full border border-stroke bg-surface">
                <button
                  type="button"
                  className="min-h-11 px-3 py-2 text-sm hover:bg-surface-2"
                  aria-label={`Apply preset ${preset.name}`}
                  onClick={() => applyPreset(preset)}
                >
                  {preset.name}
                </button>
                <button
                  type="button"
                  className="min-h-11 border-l border-stroke px-3 py-2 text-sm text-danger hover:bg-surface-2 disabled:opacity-50"
                  aria-label={`Delete preset ${preset.name}`}
                  disabled={presetBusy !== ""}
                  onClick={() => deletePreset(preset)}
                >
                  {presetBusy === `delete-${preset.id}` ? "…" : "Delete"}
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted">No presets yet — style the captions, name the look, and save it.</p>
        )}
        {presetsDropped > 0 ? (
          <p role="alert" className="text-sm text-warning">{droppedNote(presetsDropped, "preset")}{" "}
            <button type="button" className="underline" onClick={() => setPresetsRetry((n) => n + 1)}>Try again</button>
          </p>
        ) : null}
        {presetError ? (
          <p role="alert" className="text-sm text-danger">{presetError}{" "}
            <button type="button" className="underline" onClick={() => setPresetsRetry((n) => n + 1)}>Try again</button>
          </p>
        ) : null}
        {presetNote ? <p role="status" className="text-sm text-success">{presetNote}</p> : null}
      </section>

      <div className="grid gap-5 md:grid-cols-[300px_minmax(0,1fr)]">
        <section className="space-y-2">
          <h4 className="text-sm font-medium text-foreground/80">Live preview</h4>
          <div className="relative mx-auto aspect-[9/16] w-full max-w-[280px] overflow-hidden rounded-xl border border-stroke bg-[#111318]">
            {previewUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img loading="lazy" decoding="async" src={previewUrl} alt={`Caption preview for ${templateName}`} className="h-full w-full object-cover" />
            ) : (
              <div className="flex h-full items-center justify-center p-4 text-center text-sm text-white/70">
                {previewError ? "Preview unavailable." : "Loading preview…"}
              </div>
            )}
            {previewLoading && previewUrl ? (
              <span className="absolute right-2 top-2 rounded-full bg-black/70 px-2 py-1 text-xs text-white/85">
                Updating…
              </span>
            ) : null}
          </div>
          {previewError ? (
            <p role="alert" className="text-sm text-danger">
              {previewError}
            </p>
          ) : null}
          <p className="text-xs text-muted">Real caption text, rendered in the style being edited.</p>
        </section>

        <section className={`min-w-0 space-y-5 ${disabled ? "opacity-60" : ""}`}>
          {disabled ? (
            <div className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_10%,transparent)] px-3 py-2 text-sm text-warning">
              Preview only — these controls are locked. Select an influencer above to edit and
              save caption styles for them.
            </div>
          ) : null}
          <div className="space-y-2">
            <span className="text-sm font-medium text-foreground/80">Font</span>
            <div className="relative" onBlur={(e) => {
                // Tabbing out of the listbox closes it (APG popup
                // listbox); focus itself is left where Tab put it.
                if (fontOpen && !e.currentTarget.contains(e.relatedTarget as Node)) setFontOpen(false);
              }}>
              <button
                ref={fontTriggerRef}
                type="button"
                className="field flex min-h-11 w-full items-center justify-between gap-2 text-left"
                aria-label={`Font: ${draft.fontFamily ?? `AI default — ${defaultStyle.font}`}`}
                aria-expanded={fontOpen}
                aria-haspopup="listbox"
                aria-controls={fontOpen ? fontListId : undefined}
                disabled={disabled}
                onClick={() => setFontOpen((o) => !o)}
              >
                <span className="min-w-0 truncate" style={{ fontFamily: `'${chosenFontFamily}', sans-serif` }}>
                  {draft.fontFamily ?? `AI default — ${defaultStyle.font}`}
                </span>
                <span aria-hidden="true" className="shrink-0 text-muted">
                  {fontOpen ? "▴" : "▾"}
                </span>
              </button>
              {fontOpen ? (
                <>
                  {/* Click-away backdrop so the list can be dismissed without picking. */}
                  <button
                    type="button"
                    aria-hidden="true"
                    tabIndex={-1}
                    className="fixed inset-0 z-[5] cursor-default"
                    onClick={() => closeFontList(false)}
                  />
                  <div
                    ref={fontListRef}
                    id={fontListId}
                    role="listbox"
                    aria-label="Caption fonts"
                    onKeyDown={onFontListKeyDown}
                    className="absolute z-10 mt-1 max-h-64 w-full overflow-y-auto rounded-xl border border-stroke-2 bg-popover p-1 shadow-xl"
                  >
                  <button
                    type="button"
                    role="option"
                    tabIndex={-1}
                    aria-selected={draft.fontFamily === null}
                    className="block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-surface-2"
                    onClick={() => {
                      set("fontFamily", null);
                      closeFontList();
                    }}
                  >
                    <span style={{ fontFamily: `'${defaultStyle.font}', sans-serif` }}>
                      AI default — {defaultStyle.font}
                    </span>
                  </button>
                  {fonts.map((f) => (
                    <button
                      key={f.family}
                      type="button"
                      role="option"
                      tabIndex={-1}
                      aria-selected={draft.fontFamily === f.family}
                      className={`block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-surface-2 ${
                        draft.fontFamily === f.family ? "bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-success" : ""
                      }`}
                      onClick={() => {
                        set("fontFamily", f.family);
                        closeFontList();
                      }}
                    >
                      <span style={{ fontFamily: `'${f.family}', sans-serif` }}>{f.family}</span>
                      {draft.fontFamily === f.family ? <span className="ml-2 text-xs">✓</span> : null}
                    </button>
                  ))}
                  </div>
                </>
              ) : null}
            </div>
            {fontsDropped > 0 ? (
              <p role="alert" className="text-sm text-warning">{droppedNote(fontsDropped, "font")}{" "}
                <button type="button" className="underline" onClick={() => setFontsRetry((n) => n + 1)}>Try again</button>
              </p>
            ) : null}
            {fontsError ? (
              <p role="alert" className="text-sm text-danger">
                {fontsError}{" "}
                <button type="button" className="underline" onClick={() => setFontsRetry((n) => n + 1)}>Try again</button>
              </p>
            ) : null}
            <p className="break-words text-base leading-snug text-foreground/85" style={sampleStyle}>
              {SAMPLE_CAPTION_TEXT}
            </p>
            <p className="text-xs text-muted">Sample line in the chosen font.</p>

            {isAdmin ? (
            <div className="space-y-2 rounded-xl border border-stroke bg-inset p-3">
              <label className="block text-sm">
                <span className="text-foreground/70">Add a Google Font</span>
                <span className="mt-1 flex gap-2">
                  <input
                    className="field min-w-0 flex-1"
                    value={newFontName}
                    disabled={disabled || addFontBusy}
                    onChange={(e) => setNewFontName(e.target.value)}
                    placeholder="e.g. Bebas Neue"
                    aria-label="Google Font family name"
                  />
                  <button
                    type="button"
                    className="action shrink-0"
                    disabled={disabled || addFontBusy || !newFontName.trim()}
                    onClick={() => void addFont()}
                  >
                    {addFontBusy ? "Adding…" : "Add font"}
                  </button>
                </span>
              </label>
              <p className="text-xs text-muted">Only free (OFL-licensed) Google Fonts are accepted.</p>
              {addFontMessage ? (
                <p role="status" className="text-sm text-success">
                  {addFontMessage}
                </p>
              ) : null}
              {addFontError ? (
                <p role="alert" className="text-sm text-danger">
                  {addFontError}
                </p>
              ) : null}
            </div>
            ) : (
              <p className="text-xs text-muted">Adding a new font is administrator-only; pick from the registered fonts above.</p>
            )}
          </div>

          <label className="block text-sm">
            <span className="flex justify-between text-foreground/80">
              <span>Size</span>
              <span className="font-mono">{Math.round(draft.sizeScale * 100)}%</span>
            </span>
            <input
              type="range"
              min={0.5}
              max={2}
              step={0.05}
              value={draft.sizeScale}
              disabled={disabled}
              aria-label="Caption size, percent of template size" aria-valuetext={`${Math.round(draft.sizeScale * 100)} percent`}
              className="mt-2 w-full disabled:cursor-not-allowed disabled:opacity-40"
              onChange={(e) => set("sizeScale", Number(e.target.value))}
            />
            <span className="mt-0.5 flex justify-between text-xs text-muted">
              <span>50%</span>
              <span>100% (template size)</span>
              <span>200%</span>
            </span>
          </label>

          <div className="grid gap-3 sm:grid-cols-2">
            <ColourField label="Fill colour" value={draft.fill} onChange={(fill) => set("fill", fill)} disabled={disabled} />
            <ColourField
              label="Highlight colour"
              value={draft.highlight}
              onChange={(highlight) => set("highlight", highlight)}
              disabled={disabled}
            />
          </div>
          <p className="text-xs text-muted">
            The highlight colour is the keyword word the engine picks each beat — changeable here even though the AI
            picks the word.
          </p>

          <div className="space-y-3">
            <ColourField label="Stroke colour" value={draft.stroke} onChange={(stroke) => set("stroke", stroke)} disabled={disabled} />
            <label className="block text-sm">
              <span className="flex justify-between text-foreground/80">
                <span>Stroke width</span>
                <span className="font-mono">{draft.strokeWidth}px</span>
              </span>
              <input
                type="range"
                min={0}
                max={12}
                step={0.5}
                value={draft.strokeWidth}
                disabled={disabled}
                aria-label="Stroke width in pixels" aria-valuetext={`${draft.strokeWidth} pixels`}
                className="mt-2 w-full disabled:cursor-not-allowed disabled:opacity-40"
                onChange={(e) => set("strokeWidth", Number(e.target.value))}
              />
              <span className="mt-0.5 flex justify-between text-xs text-muted">
                <span>0px</span>
                <span>12px</span>
              </span>
            </label>
          </div>

          <GradientFields
            label="Fill gradient"
            value={draft.fillGradient}
            onChange={(fillGradient) => set("fillGradient", fillGradient)}
            disabled={disabled}
          />
          <GradientFields
            label="Stroke gradient"
            value={draft.strokeGradient}
            onChange={(strokeGradient) => set("strokeGradient", strokeGradient)}
            disabled={disabled}
          />

          {saveError ? (
            <p role="alert" className="panel text-sm text-danger">
              {saveError}
            </p>
          ) : null}
          {savedNote ? (
            <p role="status" className="panel text-sm text-success">
              {savedNote}
            </p>
          ) : null}
          {!disabled ? (
            <div className="sticky bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.5rem)] z-10 flex flex-wrap items-center gap-2 rounded-xl border border-stroke bg-bar p-2 backdrop-blur md:bottom-3 md:gap-3 md:p-3">
              <button type="button" className="action action-primary" disabled={!dirty || busy !== ""} onClick={() => void save()}>
                {busy === "save" ? "Saving…" : "Save style"}
              </button>
              <button type="button" className="action" disabled={!hasOverride || busy !== ""} onClick={() => void reset()}>
                {busy === "reset" ? "Resetting…" : "Reset to AI default"}
              </button>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}
