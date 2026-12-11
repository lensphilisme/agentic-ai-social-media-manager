/**
 * Shared types for the caption style editor (user, 2026-11-30).
 *
 * The AI/template picks every caption style by default; the user's choice
 * overrides exactly the fields they set. Overrides live per influencer
 * (Agent.caption_styles), keyed by video-template key plus an optional
 * "default" entry that applies to every template of that influencer.
 * There is no global store.
 */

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

export function isValidHex(value: string): boolean {
  return /^#[0-9A-Fa-f]{6}$/.test(value.trim());
}

export function normaliseHex(value: string): string {
  return value.trim().toUpperCase();
}

/** True when the override sets nothing — the AI default applies whole. */
export function isEmptyOverride(override: CaptionStyleOverride | null | undefined): boolean {
  if (!override) return true;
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
  if (!g || !g.enabled) return undefined;
  return {
    enabled: true,
    color1: normaliseHex(g.color1),
    color2: normaliseHex(g.color2),
    direction: g.direction,
  };
}

/** Canonical form for comparing two overrides (case, nulls, empty gradients). */
export function normaliseOverride(override: CaptionStyleOverride | null | undefined): CaptionStyleOverride {
  if (!override) return {};
  const out: CaptionStyleOverride = {};
  if (override.font_family) out.font_family = override.font_family;
  if (override.size_scale !== null && override.size_scale !== undefined) out.size_scale = override.size_scale;
  if (override.fill) out.fill = normaliseHex(override.fill);
  if (override.stroke) out.stroke = normaliseHex(override.stroke);
  if (override.stroke_width !== null && override.stroke_width !== undefined) out.stroke_width = override.stroke_width;
  if (override.highlight) out.highlight = normaliseHex(override.highlight);
  const fillGradient = normaliseGradient(override.fill_gradient);
  if (fillGradient) out.fill_gradient = fillGradient;
  const strokeGradient = normaliseGradient(override.stroke_gradient);
  if (strokeGradient) out.stroke_gradient = strokeGradient;
  return out;
}

/**
 * Pull the plain `detail` string out of an API error thrown by the
 * frontend api helpers ("API 400: {\"detail\": \"...\"}"), same pattern as
 * the page-connect flow. Falls back to `fallback` when unparseable.
 */
export function apiErrorDetail(cause: unknown, fallback: string): string {
  if (!(cause instanceof Error)) return fallback;
  const payload = cause.message.match(/^API \d+: ([\s\S]*)$/)?.[1];
  if (!payload) return fallback;
  try {
    const { detail } = JSON.parse(payload) as { detail?: unknown };
    if (typeof detail !== "string") return fallback;
    return detail.slice(0, 500);
  } catch {
    return fallback;
  }
}
