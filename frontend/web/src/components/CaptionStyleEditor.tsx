"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import {
  GRADIENT_DIRECTIONS,
  SAMPLE_CAPTION_TEXT,
  apiErrorDetail,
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
    enabled: g?.enabled ?? false,
    color1: g?.color1 ?? fallback1,
    color2: g?.color2 ?? fallback2,
    direction: (g?.direction as GradientDirection) ?? "vertical",
  };
}

function draftFromProps(
  defaultStyle: CaptionStyleEffective,
  override: CaptionStyleOverride | null,
): Draft {
  const fill = override?.fill ?? defaultStyle.fill ?? "#FFFFFF";
  const stroke = override?.stroke ?? defaultStyle.stroke ?? "#000000";
  const highlight = override?.highlight ?? defaultStyle.highlight ?? "#FFE500";
  return {
    fontFamily: override?.font_family ?? null,
    sizeScale: override?.size_scale ?? 1,
    fill,
    stroke,
    strokeWidth: override?.stroke_width ?? defaultStyle.stroke_width ?? 0,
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
      <span className="text-white/70">{label}</span>
      <span className="mt-1 flex items-center gap-2">
        <input
          type="color"
          aria-label={`${label} colour picker`}
          className="h-11 w-12 shrink-0 cursor-pointer rounded-lg border border-white/15 bg-transparent p-1"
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
      {!valid ? <span className="mt-1 block text-xs text-amber-200/80">Use a #RRGGBB colour.</span> : null}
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
    <div className="space-y-3 rounded-xl border border-white/10 bg-black/20 p-3">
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
            <span className="text-white/70">Direction</span>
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
  const [newFontName, setNewFontName] = useState("");
  const [addFontBusy, setAddFontBusy] = useState(false);
  const [addFontMessage, setAddFontMessage] = useState("");
  const [addFontError, setAddFontError] = useState("");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(true);
  const [previewError, setPreviewError] = useState("");
  const [busy, setBusy] = useState<"save" | "reset" | "">("");
  const [saveError, setSaveError] = useState("");
  const [savedNote, setSavedNote] = useState("");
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
        .map(
          (f) =>
            `@font-face{font-family:${JSON.stringify(f.family)};src:url(/fonts/${encodeURIComponent(f.file)}) format('truetype');font-display:swap;}`,
        )
        .join("\n"),
    [fonts],
  );
  const chosenFontFamily = draft.fontFamily ?? defaultStyle.font;
  const sampleStyle = {
    fontFamily: `'${chosenFontFamily}', sans-serif`,
    fontSize: `${Math.round(20 * draft.sizeScale)}px`,
  };

  async function fetchFonts(): Promise<CaptionFont[]> {
    const data = await apiGetJson<{ fonts: CaptionFont[] }>("/captions/fonts");
    return data.fonts || [];
  }

  useEffect(() => {
    let cancelled = false;
    fetchFonts()
      .then((list) => {
        if (!cancelled) {
          setFonts(list);
          setFontsError("");
        }
      })
      .catch((e) => {
        if (!cancelled) setFontsError(apiErrorDetail(e, "Could not load the font list."));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Live preview: POST the draft override, debounced ~400ms after any change.
  const previewKey = JSON.stringify({ video: previewVideoTemplate, override: draftOverride });
  useEffect(() => {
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
        signal: controller.signal,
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
          setPreviewUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            const next = URL.createObjectURL(blob);
            previewUrlRef.current = next;
            return next;
          });
          setPreviewLoading(false);
        })
        .catch((e: unknown) => {
          if (e instanceof DOMException && e.name === "AbortError") return;
          setPreviewError(e instanceof Error ? e.message : "Preview failed.");
          setPreviewLoading(false);
        });
    }, 400);
    return () => {
      window.clearTimeout(timer);
      previewAbort.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewKey]);

  // Revoke the preview object URL on unmount.
  useEffect(
    () => () => {
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    },
    [],
  );

  async function addFont() {
    const name = newFontName.trim();
    if (!name) return;
    setAddFontBusy(true);
    setAddFontError("");
    setAddFontMessage("");
    try {
      const data = await apiPostJson<{ font: CaptionFont }>("/captions/fonts", { name });
      setNewFontName("");
      setAddFontMessage(`Added ${data.font.family} — now in the font list.`);
      setFonts(await fetchFonts());
      setDraft((d) => ({ ...d, fontFamily: data.font.family }));
    } catch (e) {
      setAddFontError(apiErrorDetail(e, "Could not add that font."));
    } finally {
      setAddFontBusy(false);
    }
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
      <p className="text-sm text-white/65">
        Template default: {defaultStyle.font}
        {defaultStyle.all_caps ? ", all caps" : ""} · fill {defaultStyle.fill ?? "—"} · stroke{" "}
        {defaultStyle.stroke ?? "—"} {defaultStyle.stroke_width}px · highlight{" "}
        {defaultStyle.highlight ?? "—"}. Your choice overrides the AI default for the fields you change.
      </p>

      <div className="grid gap-5 md:grid-cols-[300px_minmax(0,1fr)]">
        <section className="space-y-2">
          <h4 className="text-sm font-medium text-white/80">Live preview</h4>
          <div className="relative mx-auto aspect-[9/16] w-full max-w-[280px] overflow-hidden rounded-xl border border-white/10 bg-black/40">
            {previewUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={previewUrl} alt={`Caption preview for ${templateName}`} className="h-full w-full object-cover" />
            ) : (
              <div className="flex h-full items-center justify-center p-4 text-center text-sm text-white/60">
                {previewError ? "Preview unavailable." : "Loading preview…"}
              </div>
            )}
            {previewLoading && previewUrl ? (
              <span className="absolute right-2 top-2 rounded-full bg-black/70 px-2 py-1 text-xs text-white/80">
                Updating…
              </span>
            ) : null}
          </div>
          {previewError ? (
            <p role="alert" className="text-sm text-rose-200">
              {previewError}
            </p>
          ) : null}
          <p className="text-xs text-white/60">Real caption text, rendered in the style being edited.</p>
        </section>

        <section className={`min-w-0 space-y-5 ${disabled ? "opacity-60" : ""}`} aria-disabled={disabled || undefined}>
          {disabled ? (
            <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-200/90">
              Preview only — these controls are locked. Select an influencer above to edit and
              save caption styles for them.
            </div>
          ) : null}
          <div className="space-y-2">
            <span className="text-sm font-medium text-white/80">Font</span>
            <div className="relative">
              <button
                type="button"
                className="field flex min-h-11 w-full items-center justify-between gap-2 text-left"
                aria-expanded={fontOpen}
                aria-haspopup="listbox"
                disabled={disabled}
                onClick={() => setFontOpen((o) => !o)}
              >
                <span className="min-w-0 truncate" style={{ fontFamily: `'${chosenFontFamily}', sans-serif` }}>
                  {draft.fontFamily ?? `AI default — ${defaultStyle.font}`}
                </span>
                <span aria-hidden="true" className="shrink-0 text-white/60">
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
                    onClick={() => setFontOpen(false)}
                  />
                  <div
                    role="listbox"
                    aria-label="Caption fonts"
                    className="absolute z-10 mt-1 max-h-64 w-full overflow-y-auto rounded-xl border border-white/15 bg-[#14181d] p-1 shadow-xl"
                  >
                  <button
                    type="button"
                    role="option"
                    aria-selected={draft.fontFamily === null}
                    className="block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-white/10"
                    onClick={() => {
                      set("fontFamily", null);
                      setFontOpen(false);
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
                      aria-selected={draft.fontFamily === f.family}
                      className={`block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-white/10 ${
                        draft.fontFamily === f.family ? "bg-emerald-400/10 text-emerald-100" : ""
                      }`}
                      onClick={() => {
                        set("fontFamily", f.family);
                        setFontOpen(false);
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
            {fontsError ? (
              <p role="alert" className="text-sm text-rose-200">
                {fontsError}
              </p>
            ) : null}
            <p className="break-words text-base leading-snug text-white/85" style={sampleStyle}>
              {SAMPLE_CAPTION_TEXT}
            </p>
            <p className="text-xs text-white/60">Sample line in the chosen font.</p>

            <div className="space-y-2 rounded-xl border border-white/10 bg-black/20 p-3">
              <label className="block text-sm">
                <span className="text-white/70">Add a Google Font</span>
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
              <p className="text-xs text-white/60">Only free (OFL-licensed) Google Fonts are accepted.</p>
              {addFontMessage ? (
                <p role="status" className="text-sm text-emerald-100">
                  {addFontMessage}
                </p>
              ) : null}
              {addFontError ? (
                <p role="alert" className="text-sm text-rose-200">
                  {addFontError}
                </p>
              ) : null}
            </div>
          </div>

          <label className="block text-sm">
            <span className="flex justify-between text-white/80">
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
              aria-label="Caption size, percent of template size"
              className="mt-2 w-full disabled:cursor-not-allowed disabled:opacity-40"
              onChange={(e) => set("sizeScale", Number(e.target.value))}
            />
            <span className="mt-0.5 flex justify-between text-xs text-white/60">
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
          <p className="text-xs text-white/60">
            The highlight colour is the keyword word the engine picks each beat — changeable here even though the AI
            picks the word.
          </p>

          <div className="space-y-3">
            <ColourField label="Stroke colour" value={draft.stroke} onChange={(stroke) => set("stroke", stroke)} disabled={disabled} />
            <label className="block text-sm">
              <span className="flex justify-between text-white/80">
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
                aria-label="Stroke width in pixels"
                className="mt-2 w-full disabled:cursor-not-allowed disabled:opacity-40"
                onChange={(e) => set("strokeWidth", Number(e.target.value))}
              />
              <span className="mt-0.5 flex justify-between text-xs text-white/60">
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
            <p role="alert" className="panel text-sm text-rose-200">
              {saveError}
            </p>
          ) : null}
          {savedNote ? (
            <p role="status" className="panel text-sm text-emerald-100">
              {savedNote}
            </p>
          ) : null}
          {!disabled ? (
            <div className="sticky bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.5rem)] z-10 flex flex-wrap items-center gap-2 rounded-xl border border-white/10 bg-[#101924]/95 p-2 backdrop-blur md:bottom-3 md:gap-3 md:p-3">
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
