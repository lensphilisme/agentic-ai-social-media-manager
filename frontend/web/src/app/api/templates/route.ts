import { NextRequest, NextResponse } from "next/server";
import { promises as fs } from "node:fs";
import path from "node:path";
import React from "react";
import satori from "satori";
import sharp from "sharp";
import { gatewayHeaders } from "@/lib/gateway";

/**
 * Template renderer — Satori (MPL-2.0) + Sharp.
 * POST /api/templates { template, text, display_name?, handle?, verified?, accent?, background?, text_color?, watermark?, watermark_enabled?, watermark_position?, attribution?, kicker?, label?, support?, source?, options?, body?, subtext?, slide_number?, total_slides?, engagement? }
 * Returns a PNG (default) or SVG (?format=svg).
 * The 22 template ids match the Pillow library in
 * backend/media_engine/providers/phase2_templates.py, so the same template
 * name renders the same look from either renderer. Both renderers use
 * locally bundled fonts (public/fonts/) — no network at render time.
 *
 * The element tree is built from JSON fields only — never raw HTML — so a
 * caller cannot inject markup. Text is capped per template and the route is
 * POST-only. This is a render service for the influencer's own drafts, not
 * a public image host.
 */

const MAX_TEXT: Record<string, number> = {
  "x-post": 280,
  x_post: 280,
  x_post_light: 280,
  x_post_square: 280,
  quote: 500,
  serif_quote: 500,
  portrait_quote: 500,
  bold_type: 200,
  minimal: 300,
  minimal_dark: 300,
  minimal_white: 300,
  news_headline: 200,
  story_9_16: 500,
  story_headline: 200,
  gradient_bar: 200,
  gradient_top_bar: 200,
  stat_card: 20,
  question_card: 200,
  question_binary: 200,
  carousel_cover: 200,
  carousel_body: 200,
  carousel_end: 200,
  mono_type: 300,
};

// The Pillow library uses "x_post"; accept it here as an alias for "x-post".
const ALIASES: Record<string, string> = { x_post: "x-post" };

type TemplateName = keyof typeof MAX_TEXT;

// Palette defaults mirror the Pillow registry (phase2_templates.TEMPLATES).
const PALETTES: Record<string, { bg: string; text: string; accent: string }> = {
  "x-post": { bg: "#000000", text: "#e7e9ea", accent: "#1d9bf0" },
  x_post_light: { bg: "#ffffff", text: "#0f1419", accent: "#1d9bf0" },
  x_post_square: { bg: "#000000", text: "#e7e9ea", accent: "#1d9bf0" },
  quote: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  serif_quote: { bg: "#f7f4ec", text: "#0b0f0e", accent: "#e8a020" },
  portrait_quote: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  bold_type: { bg: "#e8a020", text: "#0b0f0e", accent: "#0b0f0e" },
  minimal: { bg: "#f7f4ec", text: "#0b0f0e", accent: "#00d09e" },
  minimal_dark: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  minimal_white: { bg: "#ffffff", text: "#0b0f0e", accent: "#00d09e" },
  news_headline: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  story_9_16: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  story_headline: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  gradient_bar: { bg: "#f7f4ec", text: "#0b0f0e", accent: "#00d09e" },
  gradient_top_bar: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#e8a020" },
  stat_card: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#ffd60a" },
  question_card: { bg: "#f7f4ec", text: "#0b0f0e", accent: "#1d9bf0" },
  question_binary: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  carousel_cover: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#00d09e" },
  carousel_body: { bg: "#f7f4ec", text: "#0b0f0e", accent: "#00d09e" },
  carousel_end: { bg: "#0b0f0e", text: "#f7f4ec", accent: "#e8a020" },
  mono_type: { bg: "#f7f4ec", text: "#0b0f0e", accent: "#00d09e" },
};

const SIZES: Record<string, { width: number; height: number }> = {
  "x-post": { width: 1200, height: 675 },
  x_post_light: { width: 1200, height: 675 },
  x_post_square: { width: 1080, height: 1080 },
  quote: { width: 1080, height: 1080 },
  serif_quote: { width: 1080, height: 1080 },
  portrait_quote: { width: 1080, height: 1350 },
  bold_type: { width: 1080, height: 1080 },
  minimal: { width: 1080, height: 1080 },
  minimal_dark: { width: 1080, height: 1080 },
  minimal_white: { width: 1080, height: 1080 },
  news_headline: { width: 1080, height: 1080 },
  story_9_16: { width: 1080, height: 1920 },
  story_headline: { width: 1080, height: 1920 },
  gradient_bar: { width: 1080, height: 1080 },
  gradient_top_bar: { width: 1080, height: 1080 },
  stat_card: { width: 1080, height: 1080 },
  question_card: { width: 1080, height: 1080 },
  question_binary: { width: 1080, height: 1080 },
  carousel_cover: { width: 1080, height: 1350 },
  carousel_body: { width: 1080, height: 1350 },
  carousel_end: { width: 1080, height: 1350 },
  mono_type: { width: 1080, height: 1080 },
};

type FontEntry = { name: string; data: Buffer; weight: 400 | 700 | 900; style: "normal" };
let fontsCache: FontEntry[] | null = null;

async function loadFonts() {
  if (fontsCache) return fontsCache;
  const dir = path.join(process.cwd(), "public", "fonts");
  async function read(name: string): Promise<Buffer | null> {
    try {
      return await fs.readFile(path.join(dir, name));
    } catch {
      return null;
    }
  }
  // Each file is optional except DejaVu (the fallback); a missing bundled
  // font only loses that face, it never fails the whole route.
  const [dejavu, dejavuBold, montserrat, playfair, archivo, archivoBlack, inter,
    plex, plexBold, sourceSerif, caveat, oswald] = await Promise.all([
    read("DejaVuSans.ttf"), read("DejaVuSans-Bold.ttf"), read("Montserrat.ttf"),
    read("PlayfairDisplay.ttf"), read("Archivo[wdth,wght].ttf"),
    read("ArchivoBlack-Regular.ttf"), read("Inter[opsz,wght].ttf"),
    read("IBMPlexMono-Regular.ttf"), read("IBMPlexMono-Bold.ttf"),
    read("SourceSerif4[opsz,wght].ttf"), read("Caveat.ttf"), read("Oswald.ttf"),
  ]);
  const fonts: FontEntry[] = [];
  const add = (name: string, data: Buffer | null, weight: 400 | 700 | 900) => {
    if (data) fonts.push({ name, data, weight, style: "normal" });
  };
  add("DejaVu Sans", dejavu, 400);
  add("DejaVu Sans", dejavuBold, 700);
  add("Montserrat", montserrat, 400);
  add("Montserrat", montserrat, 700);
  add("Playfair Display", playfair, 400);
  add("Playfair Display", playfair, 700);
  add("Archivo", archivo, 400);
  add("Archivo", archivo, 700);
  add("Archivo Black", archivoBlack, 900);
  add("Inter", inter, 400);
  add("Inter", inter, 700);
  add("IBM Plex Mono", plex, 400);
  add("IBM Plex Mono", plexBold, 700);
  add("Source Serif 4", sourceSerif, 400);
  add("Source Serif 4", sourceSerif, 700);
  add("Caveat", caveat, 400);
  add("Oswald", oswald, 400);
  add("Oswald", oswald, 700);
  if (!fonts.length) throw new Error("No template fonts found in public/fonts/");
  fontsCache = fonts;
  return fonts;
}

function palette(body: Record<string, unknown>, template: string) {
  const p = PALETTES[template] ?? PALETTES.quote;
  return {
    bg: String(body.background ?? p.bg),
    text: String(body.text_color ?? p.text),
    accent: String(body.accent ?? p.accent),
  };
}

function watermarkEl(body: Record<string, unknown>, position = "bottom-right") {
  const text = String(body.watermark_text ?? body.watermark ?? "").trim();
  const enabled = body.watermark_enabled === true || (body.watermark_enabled !== false && text !== "");
  if (!enabled || !text) return null;
  const pos = String(body.watermark_position ?? position);
  const base: React.CSSProperties = {
    position: "absolute", fontSize: 28, fontFamily: "Inter, 'DejaVu Sans', sans-serif",
    color: "#ffffff", opacity: 0.5,
  };
  if (pos === "bottom-center") {
    return React.createElement("div", {
      style: { ...base, bottom: 27, left: 0, width: "100%", display: "flex", justifyContent: "center" },
    }, text);
  }
  if (pos === "bottom-left") {
    return React.createElement("div", { style: { ...base, bottom: 27, left: 27 } }, text);
  }
  if (pos === "top-right") {
    return React.createElement("div", { style: { ...base, top: 27, right: 27 } }, text);
  }
  if (pos === "top-left") {
    return React.createElement("div", { style: { ...base, top: 27, left: 27 } }, text);
  }
  return React.createElement("div", { style: { ...base, bottom: 27, right: 27 } }, text);
}

function baseDiv(body: Record<string, unknown>, template: string, extra: React.CSSProperties, children: React.ReactNode) {
  const p = palette(body, template);
  return React.createElement(
    "div",
    {
      style: {
        width: "100%", height: "100%", display: "flex", flexDirection: "column",
        backgroundColor: p.bg, color: p.text, position: "relative", ...extra,
      },
    },
    children
  );
}

function xPostElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const light = template === "x_post_light";
  const text = String(body.text ?? "");
  const name = String(body.display_name ?? "Influencer");
  const handle = String(body.handle ?? "@influencer");
  const verified = body.verified === true;
  const initial = (name.trim()[0] ?? "?").toUpperCase();
  const secondary = light ? "#536471" : "#71767b";
  return baseDiv(body, template, { padding: 48, fontFamily: "Inter, 'DejaVu Sans', sans-serif" }, [
    React.createElement(
      "div",
      { key: "top", style: { display: "flex", alignItems: "center", gap: 16 } },
      React.createElement(
        "div",
        {
          style: {
            width: 80, height: 80, borderRadius: 40, backgroundColor: p.accent,
            color: "#ffffff", display: "flex", alignItems: "center",
            justifyContent: "center", fontSize: 32, fontWeight: 700,
          },
        },
        initial
      ),
      React.createElement(
        "div",
        { style: { display: "flex", flexDirection: "column" } },
        // DESIGN-SPECS §9: name 30–34 px, handle/time 26–28 px at 1200 wide.
        React.createElement(
          "div",
          { style: { display: "flex", alignItems: "center", gap: 6, fontSize: 32, fontWeight: 700 } },
          name,
          verified ? React.createElement("span", { style: { color: p.accent, fontSize: 28 } }, "✓") : null
        ),
        React.createElement("div", { style: { fontSize: 27, color: secondary } }, handle)
      )
    ),
    React.createElement(
      "div",
      { key: "body", style: { marginTop: 32, fontSize: 32, lineHeight: 1.4, whiteSpace: "pre-wrap" } },
      text
    ),
    watermarkEl(body),
  ]);
}

function quoteElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const text = String(body.text ?? "");
  const attribution = String(body.attribution ?? "");
  const serif = template === "serif_quote" ? "Source Serif 4" : "Playfair Display";
  return baseDiv(body, template, {
    alignItems: "center", justifyContent: "center", padding: 90, textAlign: "center",
    fontFamily: `${serif}, 'DejaVu Sans', serif`,
  }, [
    React.createElement("div", { key: "mark", style: { fontSize: 150, color: p.accent, lineHeight: 1 } }, "“"),
    React.createElement(
      "div",
      { key: "text", style: { fontSize: 72, lineHeight: 1.35, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    attribution
      ? React.createElement(
          "div",
          { key: "attr", style: { marginTop: 36, fontSize: 36, color: p.accent, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
          `— ${attribution}`
        )
      : null,
    watermarkEl(body, "bottom-center"),
  ]);
}

function boldTypeElement(body: Record<string, unknown>) {
  const text = String(body.text ?? "").toUpperCase();
  return baseDiv(body, "bold_type", {
    alignItems: "center", justifyContent: "center", padding: 90, textAlign: "center",
    fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif",
  }, [
    React.createElement(
      "div",
      { key: "text", style: { fontSize: 96, lineHeight: 1.1, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    watermarkEl(body),
  ]);
}

function minimalElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const text = String(body.text ?? "");
  return baseDiv(body, template, {
    alignItems: "center", justifyContent: "center", padding: 110, textAlign: "center",
    fontFamily: "'Playfair Display', 'DejaVu Sans', serif",
  }, [
    React.createElement(
      "div",
      { key: "text", style: { fontSize: 48, lineHeight: 1.4, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    React.createElement("div", { key: "rule", style: { marginTop: 48, width: 120, height: 4, backgroundColor: p.accent } }),
    watermarkEl(body, "bottom-center"),
  ]);
}

function newsHeadlineElement(body: Record<string, unknown>) {
  const p = palette(body, "news_headline");
  const text = String(body.text ?? "");
  const kicker = String(body.kicker ?? body.display_name ?? "HEADLINE");
  return baseDiv(body, "news_headline", { padding: 80, fontFamily: "'Playfair Display', 'DejaVu Sans', serif" }, [
    React.createElement("div", { key: "bar", style: { width: 90, height: 10, backgroundColor: p.accent } }),
    React.createElement(
      "div",
      { key: "kicker", style: { marginTop: 28, fontSize: 26, color: p.accent, letterSpacing: 2, fontFamily: "Inter, 'DejaVu Sans', sans-serif", fontWeight: 700 } },
      kicker.toUpperCase()
    ),
    React.createElement(
      "div",
      { key: "text", style: { marginTop: 24, fontSize: 64, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    watermarkEl(body),
  ]);
}

function storyElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const text = String(body.text ?? "");
  const handle = String(body.handle ?? "@influencer");
  if (template === "story_headline") {
    const sub = String(body.subtext ?? body.body ?? "");
    return baseDiv(body, template, {
      alignItems: "center", padding: 90, textAlign: "center",
      fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif",
    }, [
      React.createElement(
        "div",
        { key: "text", style: { marginTop: 210, fontSize: 72, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
        text
      ),
      sub
        ? React.createElement(
            "div",
            { key: "sub", style: { marginTop: 420, fontSize: 40, lineHeight: 1.3, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
            sub
          )
        : null,
      React.createElement(
        "div",
        { key: "handle", style: { position: "absolute", bottom: 380, fontSize: 30, color: p.accent, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
        handle
      ),
      watermarkEl(body, "bottom-center"),
    ]);
  }
  return baseDiv(body, template, {
    alignItems: "center", justifyContent: "center", padding: 90, textAlign: "center",
    fontFamily: "'Playfair Display', 'DejaVu Sans', serif",
  }, [
    React.createElement("div", { key: "bar", style: { width: "100%", height: 12, backgroundColor: p.accent, position: "absolute", top: 0 } }),
    React.createElement(
      "div",
      { key: "text", style: { fontSize: 72, lineHeight: 1.3, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    React.createElement(
      "div",
      { key: "handle", style: { position: "absolute", bottom: 380, fontSize: 28, color: p.accent, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
      handle
    ),
    watermarkEl(body, "bottom-center"),
  ]);
}

function gradientBarElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const text = String(body.text ?? "");
  const sub = String(body.subtext ?? body.body ?? "");
  const accent2 = String(body.accent2 ?? "#e8a020");
  const isTop = template === "gradient_top_bar";
  return baseDiv(body, template, {
    padding: 90, fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif",
  }, [
    React.createElement("div", {
      key: "bar",
      style: isTop
        ? { position: "absolute", top: 0, left: 0, width: "100%", height: 16, backgroundColor: p.accent, backgroundImage: `linear-gradient(90deg, ${p.accent}, ${accent2})` }
        : { position: "absolute", top: 0, left: 0, width: 27, height: "100%", backgroundColor: p.accent, backgroundImage: `linear-gradient(180deg, ${p.accent}, ${accent2})` },
    }),
    React.createElement(
      "div",
      { key: "text", style: { marginTop: "auto", marginBottom: "auto", marginLeft: isTop ? 0 : 27, fontSize: 72, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    sub
      ? React.createElement(
          "div",
          { key: "sub", style: { marginLeft: isTop ? 0 : 27, fontSize: 36, lineHeight: 1.3, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
          sub
        )
      : null,
    watermarkEl(body),
  ]);
}

function statElement(body: Record<string, unknown>) {
  const p = palette(body, "stat_card");
  const text = String(body.text ?? "");
  const label = String(body.label ?? "");
  const support = String(body.support ?? body.body ?? "");
  const source = String(body.source ?? "");
  return baseDiv(body, "stat_card", {
    alignItems: "center", justifyContent: "center", padding: 90, textAlign: "center",
    fontFamily: "Inter, 'DejaVu Sans', sans-serif",
  }, [
    React.createElement(
      "div",
      { key: "num", style: { fontSize: 180, lineHeight: 1.05, fontWeight: 700, color: p.accent, fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif" } },
      text
    ),
    label
      ? React.createElement("div", { key: "label", style: { marginTop: 24, fontSize: 40, fontWeight: 700 } }, label)
      : null,
    support
      ? React.createElement("div", { key: "support", style: { marginTop: 16, fontSize: 34 } }, support)
      : null,
    source
      ? React.createElement("div", { key: "source", style: { position: "absolute", bottom: 60, fontSize: 26, color: "#969691" } }, source)
      : null,
    watermarkEl(body),
  ]);
}

function questionElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const text = String(body.text ?? "");
  const rawOptions = body.options ?? body.choices;
  const options: string[] = Array.isArray(rawOptions)
    ? rawOptions.map(String).slice(0, 4)
    : String(rawOptions ?? "").split("|").map((s) => s.trim()).filter(Boolean).slice(0, 4);
  const letters = ["A", "B", "C", "D"];
  if (template === "question_binary") {
    const [a, b] = [options[0] ?? "This", options[1] ?? "That"];
    const accent2 = String(body.accent2 ?? "#e8a020");
    return baseDiv(body, template, { padding: 90, fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif" }, [
      React.createElement(
        "div",
        { key: "q", style: { marginTop: 40, fontSize: 64, lineHeight: 1.2, fontWeight: 700, textAlign: "center", whiteSpace: "pre-wrap" } },
        text
      ),
      React.createElement(
        "div",
        { key: "a", style: { marginTop: 48, height: 220, borderRadius: 20, backgroundColor: p.accent, color: "#ffffff", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 48, fontWeight: 700 } },
        a
      ),
      React.createElement(
        "div",
        { key: "b", style: { marginTop: 16, height: 220, borderRadius: 20, backgroundColor: accent2, color: "#ffffff", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 48, fontWeight: 700 } },
        b
      ),
      React.createElement(
        "div",
        { key: "foot", style: { marginTop: "auto", fontSize: 28, color: "#969691", textAlign: "center", fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
        "Answer in the comments"
      ),
      watermarkEl(body),
    ]);
  }
  return baseDiv(body, template, { padding: 90, fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif" }, [
    React.createElement(
      "div",
      { key: "q", style: { marginTop: 40, fontSize: 64, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
      text
    ),
    ...options.map((opt, i) =>
      React.createElement(
        "div",
        {
          key: `opt-${i}`,
          style: {
            marginTop: 24, height: 90, borderRadius: 18, border: `2px solid ${p.accent}`,
            backgroundColor: "#ffffff", display: "flex", alignItems: "center", gap: 20, paddingLeft: 24,
            fontFamily: "Inter, 'DejaVu Sans', sans-serif", fontSize: 34, color: "#0b0f0e",
          },
        },
        React.createElement(
          "div",
          {
            style: {
              width: 44, height: 44, borderRadius: 22, backgroundColor: p.accent, color: "#ffffff",
              display: "flex", alignItems: "center", justifyContent: "center", fontSize: 28, fontWeight: 700,
            },
          },
          letters[i]
        ),
        opt
      )
    ),
    React.createElement(
      "div",
      { key: "foot", style: { marginTop: "auto", fontSize: 28, color: "#969691", fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
      "Answer in the comments"
    ),
    watermarkEl(body),
  ]);
}

function carouselElement(body: Record<string, unknown>, template: string) {
  const p = palette(body, template);
  const text = String(body.text ?? "");
  const total = Number(body.total_slides ?? body.total ?? 7);
  const num = Number(body.slide_number ?? 2);
  if (template === "carousel_cover") {
    // Cover body is real content (mirrors the Pillow renderer): the
    // `body`/`subtext` field, or the part after a blank line in text.
    // It used to be dropped, so covers rendered title-only.
    let heading = text;
    let coverBody = String(body.body || body.subtext || "");
    if (!coverBody && heading.includes("\n\n")) {
      const splitAt = heading.indexOf("\n\n");
      coverBody = heading.slice(splitAt + 2);
      heading = heading.slice(0, splitAt);
    }
    return baseDiv(body, template, { padding: 90, fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif" }, [
      React.createElement(
        "div",
        { key: "text", style: { marginTop: "auto", fontSize: 72, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
        heading
      ),
      coverBody.trim()
        ? React.createElement(
            "div",
            { key: "body", style: { marginTop: 32, marginBottom: "auto", fontSize: 40, lineHeight: 1.3, fontFamily: "Inter, 'DejaVu Sans', sans-serif", whiteSpace: "pre-wrap" } },
            coverBody
          )
        : React.createElement("div", { key: "spacer", style: { marginBottom: "auto", display: "flex" } }),
      React.createElement("div", { key: "bar", style: { height: 6, backgroundColor: "#3c3c3c", display: "flex" } },
        React.createElement("div", { style: { width: `${100 / total}%`, backgroundColor: p.accent } })),
      React.createElement(
        "div",
        { key: "cue", style: { marginTop: 16, display: "flex", justifyContent: "space-between", fontSize: 28, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
        React.createElement("span", { style: { color: p.accent, fontWeight: 700 } }, "Swipe →"),
        React.createElement("span", { style: { color: "#969691" } }, `1/${total}`)
      ),
      watermarkEl(body),
    ]);
  }
  if (template === "carousel_end") {
    // End body is content too (mirrors the Pillow renderer): explicit
    // subtext wins, then the `body` field, then text after a blank
    // line. "Follow for more." is only the default when none is given
    // (an explicit empty subtext suppresses it, as in Pillow).
    let heading = text;
    let endBody = String(body.body ?? "");
    if (heading.includes("\n\n")) {
      const splitAt = heading.indexOf("\n\n");
      endBody = endBody || heading.slice(splitAt + 2);
      heading = heading.slice(0, splitAt);
    }
    const sub = String(body.subtext ?? "") || endBody ||
      ("subtext" in body ? "" : "Follow for more.");
    return baseDiv(body, template, {
      alignItems: "center", justifyContent: "center", padding: 90, textAlign: "center",
      fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif",
    }, [
      React.createElement(
        "div",
        { key: "text", style: { fontSize: 72, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
        heading
      ),
      sub.trim()
        ? React.createElement("div", { key: "sub", style: { marginTop: 30, fontSize: 36, lineHeight: 1.3, color: p.accent, fontFamily: "Inter, 'DejaVu Sans', sans-serif", whiteSpace: "pre-wrap" } }, sub)
        : null,
      watermarkEl(body, "bottom-center"),
    ]);
  }
  const heading = text;
  const bodyText = String(body.body ?? "");
  return baseDiv(body, template, { padding: 90, fontFamily: "'Archivo Black', Archivo, 'DejaVu Sans', sans-serif" }, [
    React.createElement(
      "div",
      { key: "head", style: { marginTop: 60, fontSize: 56, lineHeight: 1.2, fontWeight: 700, whiteSpace: "pre-wrap" } },
      heading
    ),
    bodyText
      ? React.createElement(
          "div",
          { key: "body", style: { marginTop: 24, fontSize: 36, lineHeight: 1.3, fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
          bodyText
        )
      : null,
    React.createElement(
      "div",
      { key: "num", style: { marginTop: "auto", fontSize: 26, color: "#969691", fontFamily: "Inter, 'DejaVu Sans', sans-serif" } },
      `${num}/${total}`
    ),
    watermarkEl(body),
  ]);
}

function monoElement(body: Record<string, unknown>) {
  const text = String(body.text ?? "");
  return baseDiv(body, "mono_type", { padding: 90, fontFamily: "'IBM Plex Mono', 'DejaVu Sans', monospace" }, [
    React.createElement(
      "div",
      { key: "text", style: { marginTop: "auto", marginBottom: "auto", fontSize: 44, lineHeight: 1.4, whiteSpace: "pre-wrap" } },
      text,
      React.createElement("span", { style: { backgroundColor: "#00d09e", color: "#00d09e" } }, "▌")
    ),
    watermarkEl(body),
  ]);
}

const ELEMENTS: Record<string, (body: Record<string, unknown>, template: string) => React.ReactElement> = {
  "x-post": (b) => xPostElement(b, "x-post"),
  x_post_light: (b) => xPostElement(b, "x_post_light"),
  x_post_square: (b) => xPostElement(b, "x_post_square"),
  quote: (b) => quoteElement(b, "quote"),
  serif_quote: (b) => quoteElement(b, "serif_quote"),
  portrait_quote: (b) => quoteElement(b, "portrait_quote"),
  bold_type: (b) => boldTypeElement(b),
  minimal: (b) => minimalElement(b, "minimal"),
  minimal_dark: (b) => minimalElement(b, "minimal_dark"),
  minimal_white: (b) => minimalElement(b, "minimal_white"),
  news_headline: (b) => newsHeadlineElement(b),
  story_9_16: (b) => storyElement(b, "story_9_16"),
  story_headline: (b) => storyElement(b, "story_headline"),
  gradient_bar: (b) => gradientBarElement(b, "gradient_bar"),
  gradient_top_bar: (b) => gradientBarElement(b, "gradient_top_bar"),
  stat_card: (b) => statElement(b),
  question_card: (b) => questionElement(b, "question_card"),
  question_binary: (b) => questionElement(b, "question_binary"),
  carousel_cover: (b) => carouselElement(b, "carousel_cover"),
  carousel_body: (b) => carouselElement(b, "carousel_body"),
  carousel_end: (b) => carouselElement(b, "carousel_end"),
  mono_type: (b) => monoElement(b),
};

export async function POST(request: NextRequest) {
  // Authenticated render service, not a public image host: satori+sharp
  // is real CPU per call, so require the signed-in session (verified
  // against the backend, same gateway signing as the API proxy) and
  // reject cross-site posts before doing any work.
  const origin = request.headers.get("origin");
  let sameHost = !origin;
  if (origin) {
    try {
      const source = new URL(origin);
      sameHost = ["http:", "https:"].includes(source.protocol)
        && source.host === request.headers.get("host")?.toLowerCase();
    } catch { sameHost = false; }
  }
  if (request.headers.get("sec-fetch-site") === "cross-site" || !sameHost) {
    return NextResponse.json({ error: "Origin is not allowed" }, { status: 403 });
  }
  const cookie = request.headers.get("cookie") || "";
  const authorization = request.headers.get("authorization") || "";
  if (!cookie.includes("agentic_session=") && !authorization.startsWith("Bearer ")) {
    return NextResponse.json({ error: "Sign in required" }, { status: 401 });
  }
  const publicBase = process.env.NEXT_PUBLIC_API_BASE_URL || "";
  const base = process.env.API_BASE_URL
    || (/^https?:\/\//.test(publicBase) ? publicBase : "http://localhost:8000");
  try {
    const me = await fetch(`${base.replace(/\/$/, "")}/auth/me`, {
      headers: { cookie, authorization, ...gatewayHeaders("GET", "/auth/me") },
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    if (!me.ok) {
      return NextResponse.json({ error: "Sign in required" }, { status: 401 });
    }
  } catch {
    return NextResponse.json({ error: "Could not verify the session" }, { status: 503 });
  }
  const length = Number(request.headers.get("content-length") || 0);
  if (length > 64 * 1024) {
    return NextResponse.json({ error: "Payload too large" }, { status: 413 });
  }
  let body: Record<string, unknown>;
  try {
    body = (await request.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }
  // Auxiliary fields (body/subtext/display_name/...) reach the element
  // tree too: cap every string so one field cannot force a huge render.
  for (const value of Object.values(body)) {
    if (typeof value === "string" && value.length > 2000) {
      return NextResponse.json({ error: "A field exceeds 2000 characters" }, { status: 400 });
    }
  }
  const rawTemplate = String(body.template ?? "");
  const template = ALIASES[rawTemplate] ?? rawTemplate;
  if (!(template in MAX_TEXT)) {
    return NextResponse.json(
      { error: `template must be one of: ${Object.keys(MAX_TEXT).join(", ")}` },
      { status: 400 }
    );
  }
  const name = template as TemplateName;
  const text = String(body.text ?? "").trim();
  if (!text) return NextResponse.json({ error: "text is required" }, { status: 400 });
  if (text.length > MAX_TEXT[name]) {
    return NextResponse.json(
      { error: `text exceeds ${MAX_TEXT[name]} characters for ${name}` },
      { status: 400 }
    );
  }
  const format = request.nextUrl.searchParams.get("format") ?? "png";
  if (format !== "png" && format !== "svg") {
    return NextResponse.json({ error: "format must be png or svg" }, { status: 400 });
  }
  let fonts;
  try {
    fonts = await loadFonts();
  } catch {
    return NextResponse.json(
      { error: "Template fonts missing on the server (public/fonts/)" },
      { status: 500 }
    );
  }
  const { width, height } = SIZES[name];
  const element = ELEMENTS[name](body, name);
  let svg: string;
  try {
    svg = await satori(element, { width, height, fonts });
  } catch (err) {
    return NextResponse.json(
      { error: `Template render failed: ${err instanceof Error ? err.message : String(err)}` },
      { status: 500 }
    );
  }
  if (format === "svg") {
    return new NextResponse(svg, {
      headers: { "content-type": "image/svg+xml", "cache-control": "no-store" },
    });
  }
  try {
    const png = await sharp(Buffer.from(svg)).png().toBuffer();
    return new NextResponse(new Uint8Array(png), {
      headers: { "content-type": "image/png", "cache-control": "no-store" },
    });
  } catch (err) {
    return NextResponse.json(
      { error: `PNG conversion failed: ${err instanceof Error ? err.message : String(err)}` },
      { status: 500 }
    );
  }
}
