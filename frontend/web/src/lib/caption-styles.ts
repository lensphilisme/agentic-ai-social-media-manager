/**
 * Shared types for the caption style editor (user, 2026-11-30).
 *
 * The AI/template picks every caption style by default; the user's choice
 * overrides exactly the fields they set. Overrides live per influencer
 * (Agent.caption_styles), keyed by video-template key plus an optional
 * "default" entry that applies to every template of that influencer.
 * There is no global store.
 */

import { asArr, bool, cleanRows, idNum, isRec, num, str, type Rec } from "./api-shape";


export type GradientDirection = "vertical" | "horizontal" | "diagonal";

export type GradientSpec = {
  enabled: boolean;
  color1: string;
  color2: string;
  direction: GradientDirection;
};

export type CaptionStyleOverride = {
  font_family?: string | null;
  size_scale?: number | null;
  fill?: string | null;
  stroke?: string | null;
  stroke_width?: number | null;
  highlight?: string | null;
  fill_gradient?: GradientSpec | null;
  stroke_gradient?: GradientSpec | null;
};

/** The effective style shape returned by GET /influencers/{id}/caption-styles. */
export type CaptionStyleEffective = {
  font: string;
  font_file: string;
  size_ratio: number;
  fill: string | null;
  highlight: string | null;
  stroke: string | null;
  stroke_width: number;
  all_caps: boolean;
  position: string;
};

export type CaptionTemplateStyle = {
  key: string;
  name: string;
  caption_template: string;
  default: CaptionStyleEffective;
  override: CaptionStyleOverride | null;
  effective: CaptionStyleEffective;
  overridden: boolean;
};

export type CaptionFont = {
  family: string;
  file: string;
  variable: boolean;
  source: string;
  licence: string;
};

export const SAMPLE_CAPTION_TEXT = "What if the Moon vanished tonight? $40,000";

export const GRADIENT_DIRECTIONS: { value: GradientDirection; label: string }[] = [
  { value: "vertical", label: "Top to bottom" },
  { value: "horizontal", label: "Left to right" },
  { value: "diagonal", label: "Diagonal" },
];

export function isValidHex(value: unknown): value is string {
  return typeof value === "string" && /^#[0-9A-Fa-f]{6}$/.test(value.trim());
}

export function normaliseHex(value: unknown): string {
  return typeof value === "string" ? value.trim().toUpperCase() : "";
}

/** True when the override sets nothing — the AI default applies whole. */
export function isEmptyOverride(override: CaptionStyleOverride | null | undefined): boolean {
  if (!override || typeof override !== "object" || Array.isArray(override)) return true;
  return (
    (override.font_family ?? null) === null &&
    (override.size_scale ?? null) === null &&
    (override.fill ?? null) === null &&
    (override.stroke ?? null) === null &&
    (override.stroke_width ?? null) === null &&
    (override.highlight ?? null) === null &&
    !(override.fill_gradient?.enabled ?? false) &&
    !(override.stroke_gradient?.enabled ?? false)
  );
}

function normaliseGradient(g: GradientSpec | null | undefined): GradientSpec | undefined {
  if (!g || typeof g !== "object" || !g.enabled) return undefined;
  if (!isValidHex(g.color1) || !isValidHex(g.color2)) return undefined;
  return {
    enabled: true,
    color1: normaliseHex(g.color1),
    color2: normaliseHex(g.color2),
    direction: g.direction,
  };
}

/** Canonical form for comparing two overrides (case, nulls, empty gradients). */
export function normaliseOverride(override: CaptionStyleOverride | null | undefined): CaptionStyleOverride {
  if (!override || typeof override !== "object" || Array.isArray(override)) return {};
  const out: CaptionStyleOverride = {};
  if (typeof override.font_family === "string" && override.font_family) out.font_family = override.font_family.slice(0, 120);
  if (override.size_scale !== null && override.size_scale !== undefined) out.size_scale = override.size_scale;
  if (isValidHex(override.fill)) out.fill = normaliseHex(override.fill);
  if (isValidHex(override.stroke)) out.stroke = normaliseHex(override.stroke);
  if (override.stroke_width !== null && override.stroke_width !== undefined) out.stroke_width = override.stroke_width;
  if (isValidHex(override.highlight)) out.highlight = normaliseHex(override.highlight);
  const fillGradient = normaliseGradient(override.fill_gradient);
  if (fillGradient) out.fill_gradient = fillGradient;
  const strokeGradient = normaliseGradient(override.stroke_gradient);
  if (strokeGradient) out.stroke_gradient = strokeGradient;
  return out;
}

/**
 * The frontend api helpers throw plain-language messages, so the
 * message itself is the detail. Falls back when there is none.
 */
export function apiErrorDetail(cause: unknown, fallback: string): string {
  if (!(cause instanceof Error) || !cause.message.trim()) return fallback;
  return cause.message.slice(0, 500);
}

/**
 * Wave 66: shape guards for everything the caption panels fetch.
 * A template/font/preset row that cannot be shown honestly is
 * dropped (and counted by the caller); colours that are not
 * #RRGGBB become null instead of reaching colour inputs / CSS.
 */

const hexOrNull = (v: unknown): string | null => (isValidHex(v) ? normaliseHex(v) : null);

function cleanGradient(v: unknown): GradientSpec | null {
  if (!isRec(v) || v.enabled !== true) return null;
  const color1 = hexOrNull(v.color1);
  const color2 = hexOrNull(v.color2);
  if (!color1 || !color2) return null;
  const direction = GRADIENT_DIRECTIONS.some((d) => d.value === v.direction)
    ? (v.direction as GradientDirection) : "vertical";
  return { enabled: true, color1, color2, direction };
}

/** An override dict from the API, or null when it sets nothing usable. */
export function cleanOverride(v: unknown): CaptionStyleOverride | null {
  if (!isRec(v)) return null;
  const out: CaptionStyleOverride = {};
  if (typeof v.font_family === "string" && v.font_family) out.font_family = v.font_family.slice(0, 120);
  const size = num(v.size_scale, NaN);
  if (Number.isFinite(size) && size > 0) out.size_scale = Math.min(4, Math.max(0.1, size));
  out.fill = hexOrNull(v.fill);
  out.stroke = hexOrNull(v.stroke);
  out.highlight = hexOrNull(v.highlight);
  const strokeWidth = num(v.stroke_width, NaN);
  if (Number.isFinite(strokeWidth)) out.stroke_width = Math.min(50, Math.max(0, strokeWidth));
  out.fill_gradient = cleanGradient(v.fill_gradient);
  out.stroke_gradient = cleanGradient(v.stroke_gradient);
  return isEmptyOverride(out) ? null : out;
}

/** The stored per-template override dict (key -> override). */
export function cleanRawStyles(v: unknown): Record<string, CaptionStyleOverride> {
  const out: Record<string, CaptionStyleOverride> = {};
  if (!isRec(v)) return out;
  for (const [key, value] of Object.entries(v).slice(0, 200)) {
    const override = cleanOverride(value);
    if (override && key.length <= 120) out[key] = override;
  }
  return out;
}

function cleanEffective(v: unknown): CaptionStyleEffective | null {
  if (!isRec(v)) return null;
  const font = str(v.font, "", 120);
  if (!font) return null;
  return {
    font,
    font_file: str(v.font_file, "", 200),
    size_ratio: Math.min(1, Math.max(0.001, num(v.size_ratio, 0.05))),
    fill: hexOrNull(v.fill),
    highlight: hexOrNull(v.highlight),
    stroke: hexOrNull(v.stroke),
    stroke_width: Math.min(50, Math.max(0, num(v.stroke_width, 0))),
    all_caps: bool(v.all_caps),
    position: str(v.position, "bottom", 40) || "bottom",
  };
}

/** One GET /influencers/{id}/caption-styles template row. */
export function cleanCaptionTemplate(row: Rec): CaptionTemplateStyle | null {
  const key = str(row.key, "", 120);
  const def = cleanEffective(row.default);
  if (!key || !def) return null;
  return {
    key,
    name: str(row.name, key, 200) || key,
    caption_template: str(row.caption_template, "", 120),
    default: def,
    override: cleanOverride(row.override),
    effective: cleanEffective(row.effective) ?? def,
    overridden: bool(row.overridden),
  };
}

export function cleanCaptionTemplates(raw: unknown): { rows: CaptionTemplateStyle[]; dropped: number } {
  return cleanRows(raw, cleanCaptionTemplate, (t) => t.key);
}

export function cleanCaptionFonts(raw: unknown): { rows: CaptionFont[]; dropped: number } {
  return cleanRows(raw, (row) => {
    const family = str(row.family, "", 120);
    if (!family) return null;
    return {
      family,
      file: str(row.file, "", 200),
      variable: bool(row.variable),
      source: str(row.source, "", 120),
      licence: str(row.licence, "", 120),
    };
  }, (f) => f.family);
}

export type CaptionPresetRow = { id: number; name: string; override: CaptionStyleOverride };

export function cleanCaptionPresets(raw: unknown): { rows: CaptionPresetRow[]; dropped: number } {
  return cleanRows(raw, (row) => {
    const id = idNum(row.id);
    const name = str(row.name, "", 200);
    if (id === null || !name) return null;
    return { id, name, override: cleanOverride(row.override) ?? {} };
  }, (p) => p.id);
}

/** Preview join inputs: video templates + ASS caption templates. */
export function cleanPreviewTemplates(
  videoRaw: unknown, assRaw: unknown,
): { rows: CaptionTemplateStyle[]; dropped: number } {
  const ass = new Map<string, Rec>();
  for (const item of asArr(assRaw)) {
    if (isRec(item) && typeof item.key === "string") ass.set(item.key, item);
  }
  let dropped = 0;
  const rows: CaptionTemplateStyle[] = [];
  const seen = new Set<string>();
  for (const item of asArr(videoRaw)) {
    const key = isRec(item) ? str(item.key, "", 120) : "";
    const pipeline = isRec(item) && isRec(item.pipeline) ? item.pipeline : null;
    const base = pipeline ? ass.get(str(pipeline.caption_template, "", 120)) : undefined;
    const def = base ? cleanEffective({
      font: base.font_name, font_file: base.font_file, size_ratio: base.size_ratio,
      fill: base.primary, highlight: base.accent, stroke: base.outline,
      stroke_width: base.outline_width, all_caps: base.all_caps, position: base.position,
    }) : null;
    if (!key || !base || !def || seen.has(key)) { dropped += 1; continue; }
    seen.add(key);
    rows.push({
      key, name: str((item as Rec).name, key, 200) || key,
      caption_template: str(base.key, "", 120),
      default: def, override: null, effective: def, overridden: false,
    });
  }
  return { rows, dropped };
}
