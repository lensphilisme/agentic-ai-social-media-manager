"""Deep video templates — visual systems the LLM uses to create video (P4).

A "video template" here is NOT a script and NOT a caption preset. It is a
pixel-by-pixel VISUAL system: framing, on-screen text placement/size as % of
frame, B-roll rules, cut rhythm, transitions, colour, caption mapping, and
the exact prompt block the LLM gets for script+visuals. Research basis:
``docs/research/video-visuals.md``.

Each template's ``prompt_block`` is a COMPLETE AI-video-generation prompt:
the exact prompt to feed an AI video model so it generates a video in that
style — subject/scene, framing, camera, render look, colour palette, shot
rhythm, on-screen text rules — plus the script guidance for the narration.
The 3D what-if template is built DIRECTLY from frames watched live in the
browser, frame by frame, 2026-11-29 — first two vertical 9:16 what-if
Shorts (19:35–19:39 EST), then 20 more in Latest order (19:59–20:14 EST),
folded in as fixed core + variables; the other five are built the same way
from 10 videos per system watched live 2026-11-29 21:57–22:18 EST
(``docs/research/watched-visuals-02-faceless.md`` through
``-06-storyteller.md``, folded into ``video-visuals.md`` §§2–6). No AI-video
model runs here — there is no AI-video key — so the prompt is the
deliverable; the local pipeline only proves the template still renders.

Each template is a real pipeline choice, not a label:

- ``visual_grammar`` — the visual system, in measurable terms.
- ``prompt_block`` — the exact text block composed into the generation
  prompt by the prompt loader (``backend/prompts/loader.py``), like the
  prompt pack. It is prompt text, not a comment.
- ``pipeline`` — the render settings actually applied: caption template
  (a P0 key), MoneyPrinter overrides (only keys this render path honours —
  see :data:`HONOURED_MPT_OVERRIDE_KEYS`), pacing niche (a row in the P3
  pacing table), BPM category, hold kind, render style.

A template is a caption style + a visual format. Caption styles are
shared across templates by design — several templates use the same
caption font and colour, which is normal: the VISUAL is what differs
between templates (framing, geometry, motion, render look, palette,
shot rhythm). Nothing here forces a unique caption style per template.

Local renders use per-sentence moving visual segments from
``backend/video_pipeline/visuals.py``: a Muse gateway scene image
(free, ``kind="image"``) when the gateway is the configured provider,
else locally generated motion art (template palette + topic motif,
Ken Burns move) — NEVER a solid-colour/caption-only segment (that was
the 2026-12-17 What-If defect). This renderer has no 3D engine, no
stock footage (no Pexels key), no real faces, no gameplay library. The
templates reproduce the EDITING grammar — cut rhythm, caption style/
position, zoom rules, colour discipline, loop ending — not the footage.
Every finished render passes the caption-only QA gate
(``visuals.assert_visual_layer``) or raises.

Default: :data:`DEFAULT_VIDEO_TEMPLATE` (``"zack-d-style"``) — the picker's
starting selection, shown in the UI. It is NOT applied by the backend:
the generation path requires an explicit choice, and
:func:`resolve_video_template` raises ``ValueError`` for ``None``/empty
instead of silently falling back. Unknown keys also raise ``ValueError``
(mapped to HTTP 400 by the manual route).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from backend.captions.ass_templates import TEMPLATES as CAPTION_TEMPLATES
from backend.video_pipeline.moneyprinter_config import (
    BPM_BY_CATEGORY,
    HOLD_TABLE,
    MPT_DEFAULTS,
)

#: Pacing niches with a row in the P3 pacing table
#: (``backend/orchestrator/pacing.py`` SEEDS) plus the global fallback.
#: The test cross-checks this set against the real SEEDS list.
PACING_NICHES = frozenset({
    "general", "documentary", "history", "what-if", "comedy",
    "motivation", "finance", "education", "news",
})

#: MoneyPrinter override keys this render path actually honours, in
#: ``render_mpt_style_video``. A key that exists in MPT_DEFAULTS but is
#: NOT honoured here (e.g. ``font_size`` — the caption template owns it)
#: is rejected loudly instead of being recorded and ignored.
HONOURED_MPT_OVERRIDE_KEYS = frozenset({
    "max_clip_duration",      # clamps each segment's duration (seconds)
    "video_transition_mode",  # None = hard cuts only; "ZoomIn" = punch on emphasis
    "bgm_volume",             # base music level; ducking is mandatory, see spec §4.5
})

THUMBNAILS_DIR = Path(__file__).resolve().parent / "thumbnails"

#: The picker's starting selection, shown in the UI (the Studio picker
#: pre-selects this card and the Templates page marks it "default").
#: It is a UI starting point only — the backend NEVER applies it on its
#: own: generate_ai_video and resolve_video_template require an explicit
#: key and raise ValueError for None/empty.
DEFAULT_VIDEO_TEMPLATE = "zack-d-style"


class VisualGrammar(BaseModel):
    """The visual system, in measurable terms (see video-visuals.md)."""

    framing: str
    text_placement: str  # position as % of frame height + horizontal rule
    # text_size_pct is the SMALL auto-caption/subtitle track text height
    # as % of frame height. When a template also carries big burned-in
    # graphic type (documentary title cards), that size is title_size_pct.
    text_size_pct: float
    title_size_pct: float | None = None  # burned-in graphic title type height, % of frame height
    broll_rules: str
    cut_rhythm_s: str  # e.g. "every 2-4 s"
    cuts_per_min: str  # working range from guides, e.g. "15-30"
    transitions: str
    color_palette: str
    caption_template: str  # P0 caption key
    caption_notes: str
    shot_hold_s: str
    zoom_rules: str
    sound: str
    ending: str  # loop / payoff ending rule


class PipelineSettings(BaseModel):
    """Render settings actually applied by the video flow."""

    caption_template: str
    # P5: optional second caption template rendered per-group (see
    # backend/captions/ass_templates.py build_ass group_template=...).
    # Finance uses it for the headline-card half of its two-system burn.
    secondary_caption_template: str | None = None
    # P4 proposal 4: per-template captions mode — "captions" (burn the
    # caption track) or "none" (wordless: no captions burned at all).
    # Default "captions", so every template is unaffected unless it opts
    # in; a template may opt in to "none" for a wordless variant (no
    # captions burned at all). The render flow reads
    # this as the default when the caller passes no explicit mode.
    captions_mode: str = "captions"
    mpt_overrides: dict = Field(default_factory=dict)
    pacing_niche: str
    bpm_category: str
    hold_kind: str
    render_style: str = "moneyprinter"  # classic | moneyprinter


class VideoTemplate(BaseModel):
    """One deep video template."""

    key: str
    name: str
    system: str  # which researched system this encodes (§ in video-visuals.md)
    description: str
    visual_grammar: VisualGrammar
    prompt_block: str
    pipeline: PipelineSettings


def _grammar(*, caption_template: str, **kwargs) -> VisualGrammar:
    return VisualGrammar(caption_template=caption_template, **kwargs)


VIDEO_TEMPLATES: dict[str, VideoTemplate] = {
    "zack-d-style": VideoTemplate(
        key="zack-d-style",
        name="What-If",
        system="video-visuals.md §1",
        description=(
            "Big what-if question, close-ups and cutaways, a cut every 3–4 "
            "seconds, payoff before the end."
        ),
        visual_grammar=_grammar(
            caption_template="what_if_pop",
            framing=(
                "One subject dead-centre, filling 60–90% of frame height, "
                "tight headroom; wide shots rare. Shot progression: wide → "
                "medium → tight → macro → abstract. Same stylised models in "
                "every video (same man and woman, white t-shirts, jeans, "
                "red/brown shoes); flat teal/cyan studio background "
                "alternating with ONE detailed interior or exterior per video."
            ),
            text_placement="Centred in the lower third, ~15–20% up from the bottom — just above the platform UI.",
            text_size_pct=8.0,  # ~1/12 of frame height; caption registry ceiling
            broll_rules=(
                "Each shot is ONE subject, dead-centre. Transformations "
                "(freezing, shattering, melting) happen in place, in the same "
                "framing — the material changes instead of a cut. Slow, "
                "deliberate hand and body gestures — the motion is in the "
                "hands and the subject, not the camera. Scale trick per "
                "video: macro, miniature, cosmic, or human-scale comparison. "
                "Key-object geometry: torus, glass cylinder, sphere, helix "
                "ribbon, tiled grids, receding roads, cross-sections."
            ),
            cut_rhythm_s="every 3–4 s (~8–10 shots in ~35 s); videos 21–31 s (53–57 s with more cuts/locations)",
            cuts_per_min="14–18",
            transitions=(
                "Hard cuts only — no fades, dissolves, or wipes. The cut is "
                "replaced by a material/effect change in place."
            ),
            color_palette=(
                "ONE palette per video: warm/earthy (browns, ochre, rust-red, "
                "saturated orange + yellow, one cool blue glow as contrast) OR "
                "cold monochrome-blue (flat bright blue, pale blue-white frost, "
                "white ice, pink/red tissue as the only warm accents). The "
                "studio background is flat teal/cyan."
            ),
            caption_notes=(
                "One caption at a time, 2–4 words, bold white rounded sans, "
                "thick black outline, ~1/12 of frame height, changing every "
                "2–3 s. The caption sometimes drops out entirely in purely "
                "visual or opening frames, and a single word is sometimes set "
                "larger. No title card, no lower-third, no end card."
            ),
            shot_hold_s="3–4 s per shot; longest hold ~7 s",
            zoom_rules=(
                "Locked-off per shot. Shot changes only by hard cuts — "
                "close-up, medium, top-down, low-angle. Shallow depth of "
                "field, blurred foreground/background layers. Allowed moves "
                "only: slow push-in, slow tilt-down, slow floating drift, "
                "vertical track down with the subject while the background "
                "scrolls. No orbit, whip-pan, or handheld shake."
            ),
            sound="Calm narration; quiet score ducked under the voice.",
            ending=(
                "Payoff arrives BEFORE the end; closing frame rhymes with the "
                "hook (same subject, reframed) so the clip loops."
            ),
        ),
        prompt_block=(
            "VIDEO TEMPLATE — What-If:\n"
            "GENERATE THIS VIDEO: vertical 9:16 stylised-realistic 3D animation — "
            "a fully computer-generated 3D animated short film, NOT "
            "live-action, NOT photorealistic, NOT filmed footage. Every "
            "character is a stylised 3D animated model — smooth slightly "
            "plastic skin, clean glossy hair, fabric and metal — never a "
            "real filmed person, never a photograph, never photorealistic "
            "skin or hair. SILENT — visuals only: no audio, no speech, no "
            "dialogue, no talking, no lip movement, no music, no sound "
            "effects. The characters never speak — the story is told by "
            "visuals only; narration and captions are added separately by "
            "our system, never by the generator. NO TEXT ON SCREEN — no captions, no titles, no words, no letters, no numbers as text, no lower-thirds, no watermarks; the image contains zero readable text. It is about one 'what if' "
            "question. FIXED CORE — the same in every "
            "video: the same stylised models (the same man and woman, white "
            "t-shirts, jeans, red/brown shoes); a flat teal/cyan studio "
            "background alternating with ONE detailed interior or exterior "
            "per video, never more than one real location per idea; static "
            "camera with shot changes only by hard cuts; slow, deliberate "
            "hand and body gestures — the motion is in the hands and the "
            "subject, not the camera; one shared caption system (see TEXT). "
            "FRAMING: one subject dead-centre, filling 60–90% of frame "
            "height, tight headroom; wide shots rare. Shot progression: wide "
            "→ medium → tight → macro → abstract. At least one shot is set "
            "in the flat teal/cyan studio — the clip never stays in the "
            "detailed location for every shot. CAMERA: locked-off per "
            "shot — no orbit, whip-pan, or handheld shake. Shot changes only "
            "by hard cuts — close-up, medium, top-down, low-angle. Shallow "
            "depth of field, blurred foreground/background layers. Movement "
            "lives in the subject, the material change, or a slow drift. "
            "Allowed moves only: slow push-in, slow tilt-down, slow floating "
            "drift, vertical track down with the subject while the background "
            "scrolls. LOOK: stylised-realistic, not photoreal — smooth, "
            "slightly plastic skin; clean glossy hair, fabric, metal; bright "
            "even high-key light; flat background, almost no cast shadow; "
            "warm practical glow where the scene needs it. Every person and object on screen is a stylised 3D animated model — never a real filmed person, never a photograph, never photorealistic skin or hair. Materials tell "
            "the story: granular displaced dirt and rock, hi-vis fabric, "
            "painted machine metal, emissive lava, glossy molecules, matte "
            "frosted ice, wet glossy tissue. Shallow depth of field in macro "
            "shots. COLOUR: one palette per video — warm and earthy (browns, "
            "ochre, rust-red, saturated orange and yellow, one cool blue "
            "glow as contrast) OR cold monochrome-blue (flat bright blue, "
            "pale blue-white frost, white ice, pink and red tissue as the "
            "only warm accents). The studio background is flat teal/cyan. "
            "RHYTHM: hard cuts only — no fades, dissolves, or wipes. About "
            "8–10 shots in 35 seconds, 3–4 seconds each; longest hold about "
            "7 seconds. Transformations (freezing, shattering, melting) "
            "happen in place, in the same framing — the material changes "
            "instead of a cut. Length 21–31 seconds for most videos; 53–57 "
            "seconds for the ones with more cuts and locations. TEXT: (added by our system afterwards, NOT by the generator): one "
            "caption at a time, 2–4 words, bold white rounded sans-serif, "
            "thick black outline, centred in the lower third about 15–20% up "
            "from the bottom, about 1/12 of frame height, changing every "
            "2–3 seconds with each shot. The caption sometimes drops out "
            "entirely in purely visual or opening frames, and a single word "
            "is sometimes set larger. No title card, no lower-third, no end "
            "card. Labels only where the scene needs one (a depth label with "
            "a down-arrow). The end question is the final caption on its "
            "own, after the payoff caption — never two captions on screen "
            "at once.\n"
            "VARIABLES — pick one of each per video: PHYSICS: fire, snow, "
            "flight, recoil, drilling, cutting, heating, electricity, "
            "floating, rotation, shattering, melting. SCALE TRICK (the key "
            "device for making an idea visible): macro (a flea made huge, "
            "tweezers placing a tiny horseshoe), miniature (a tiny chef "
            "inside a microwave), cosmic (a DNA helix flying past planets), "
            "or human-scale comparison (a small batter against a stadium "
            "crowd, a giant foreground leg against a small background guard). "
            "KEY-OBJECT GEOMETRY: torus (bagel), glass cylinder (revolving "
            "door), sphere (lamp), helix ribbon (DNA), tiled grids, receding "
            "roads and cinema rows, cross-sections and cutaways. MATH AS "
            "PROP ONLY: on-screen math is rare — prices on tags, a "
            "speedometer (0–240 km/h), a phone UI (time, missed calls), a "
            "fridge clock, a status panel. Most videos have no numbers at "
            "all — scale is shown by comparison, not by figures.\n"
            "SCRIPT: open mid-action on the most dramatic moment — hook in "
            "the first second, no greeting, no context. Then context (1–2 "
            "sentences, only what raises the stakes), conflict (2–3 "
            "sentences: what went wrong, what is at risk), payoff before the "
            "end (final sentence: the resolution — end on it, never past "
            "it). One quotable concrete fact per beat — a number only when "
            "the scene needs one, since most videos have no numbers at all; "
            "scale is shown by comparison. End with a question for the "
            "comments. Short sentences — captions carry 2–4 words per beat."
        ),
        pipeline=PipelineSettings(
            caption_template="what_if_pop",
            mpt_overrides={
                "max_clip_duration": 4,
                "video_transition_mode": None,
                # Grammar: quiet score ducked under the voice.
                "bgm_volume": 0.12,
            },
            pacing_niche="what-if",
            bpm_category="upbeat",
            hold_kind="standard",
            render_style="moneyprinter",
        ),
    ),
    "crayo-style": VideoTemplate(
        key="crayo-style",
        name="Faceless Short",
        system="video-visuals.md §2",
        description=(
            "Faceless short: full-bleed gameplay underneath, story text "
            "overlaid on top, one text style throughout."
        ),
        visual_grammar=_grammar(
            caption_template="crayo_karaoke",
            framing=(
                "Vertical 9:16. One continuous first-person forward run "
                "fills the whole frame, full-bleed — blocky parkour "
                "gameplay, saturated and heavily compressed, always moving "
                "forward, jumping, climbing or falling. The story text sits "
                "on top of the gameplay as an overlay, never beside it: a "
                "centred screenshot card, a chat card in the upper third, "
                "or large captions in the centre. Two flat layers only — "
                "moving background, readable foreground — never two panes, "
                "no dividing line."
            ),
            text_placement=(
                "Dead centre for large captions, lower third or "
                "lower-middle for caption variants, chat card in the upper "
                "third — sized to read on a phone without pausing; never "
                "the bottom 15%."
            ),
            text_size_pct=5.8,
            broll_rules=(
                "One continuous forward run, no cuts in the gameplay — the "
                "motion is the run plus the text layer changing. Three text "
                "treatments: a static story screenshot on a white card, "
                "large word-by-word captions, or a fake-chat screenshot "
                "with bubbles popping in and scrolling up. A card may hand "
                "over to captions mid-video."
            ),
            cut_rhythm_s="no cuts in the gameplay — one continuous run; the text layer changes instead (caption swaps, bubble pop-ins, whole-card swaps)",
            cuts_per_min="0",
            transitions="No wipes, fades, or transitions — the run continues and the text layer swaps by hard change.",
            color_palette=(
                "The gameplay's own saturated palette — lava orange, ice "
                "blue-green, sandstone, grass and sky, heavily compressed. "
                "White text with a thick black outline; the highlight, when "
                "there is one, is yellow, pink/magenta, or yellow on a dark "
                "bar — never one fixed accent, often none at all."
            ),
            caption_notes=(
                "Three treatments, one per video: a story screenshot on a "
                "white card; large white captions with a thick black "
                "outline, highlight yellow or pink/magenta or none; "
                "fake-chat bubbles popping in and scrolling up. ONE style "
                "for the whole video — mid-video style drift is a defect "
                "(a card handing over to captions is the one observed "
                "hybrid)."
            ),
            shot_hold_s="One continuous run — no shot holds; the text layer swaps phrase by phrase",
            zoom_rules=(
                "Never a zoom as a camera move — the run moves forward, "
                "jumps, climbs or falls. The only zoom observed is a slow "
                "pan/zoom on a static screenshot, inside the text layer."
            ),
            sound=(
                "AI voiceover, one consistent voice per video. The script "
                "must be specific (numbers, names, a real payoff)."
            ),
            ending="Ends on the payoff line over the running gameplay — the end returns to the start, no end card, so the clip loops seamlessly.",
        ),
        prompt_block=(
            "VIDEO TEMPLATE — Faceless Short:\n"
            "GENERATE THIS VIDEO: vertical 9:16 faceless short. SILENT — visuals only: no audio, no speech, no dialogue, no talking, no lip movement, no music, no sound effects. Narration and captions are added separately by our system, never by the generator. NO TEXT ON SCREEN — no captions, no titles, no words, no letters, no numbers as text, no lower-thirds, no watermarks; the image contains zero readable text. FRAMING: "
            "one continuous first-person forward run fills the whole "
            "frame, full-bleed — the camera IS the player, first-person "
            "point of view: no character visible in frame, never the "
            "player seen from behind, hands at most. Blocky parkour "
            "gameplay, saturated and "
            "heavily compressed, the camera always moving forward, "
            "jumping, climbing or falling. The story text sits on top of "
            "the gameplay as an overlay, never beside it: a centred "
            "screenshot card, a chat card in the upper third, or large "
            "captions in the centre. Two flat layers only — moving "
            "background, readable foreground. CAMERA: the first-person gameplay camera "
            "never cuts, never pans to a new scene, never zooms; the run "
            "just continues. The only movement in the text layer is the "
            "text itself changing. LOOK: blocky, saturated, low-resolution "
            "gameplay — lava orange, ice blue-green, sandstone, grass and "
            "sky — with crisp high-contrast text over it. No presenter on "
            "camera. COLOUR: the gameplay's own saturated palette; white "
            "text with a thick black outline; the highlight word, when "
            "there is one, is yellow, pink/magenta, or yellow on a dark "
            "bar — never a fixed accent, and often no highlight at all. "
            "RHYTHM: no cuts in the gameplay — one continuous run. The "
            "text changes instead: phrase-by-phrase caption swaps, chat "
            "bubbles popping in and scrolling up, or a rapid hard swap of "
            "whole chat cards. No wipes, fades, or transitions. The end "
            "returns to the start, so the clip loops seamlessly — no end "
            "card. TEXT: (added by our system afterwards, NOT by the generator): exactly one of three treatments per video: (a) a "
            "static screenshot of the story post on a white card; (b) "
            "large word-by-word captions that reveal word by word — "
            "never more than 3–4 words on screen at once, never a full "
            "sentence at once — white with a thick black outline, dead "
            "centre or lower third; (c) a fake-chat "
            "screenshot, bubbles popping in and scrolling up in the upper "
            "third. One caption style for the whole video, never changing "
            "mid-video — except a card that hands over to captions.\n"
            "SCRIPT: hook in the first line — a question, a number, or a "
            "contradiction; no greeting, no summary. One idea per sentence; "
            "each sentence is one text beat the viewer reads while the run "
            "continues underneath. A specific, checkable fact in every beat "
            "(a number, a name, a date) — generic lines read as unoriginal. "
            "End on a payoff line that delivers what the hook promised."
        ),
        pipeline=PipelineSettings(
            caption_template="crayo_karaoke",
            mpt_overrides={
                "max_clip_duration": 5,
                "video_transition_mode": None,
                "bgm_volume": 0.2,
            },
            pacing_niche="education",
            bpm_category="standard",
            hold_kind="standard",
            render_style="moneyprinter",
        ),
    ),
    "documentary-style": VideoTemplate(
        key="documentary-style",
        name="Science Documentary",
        system="video-visuals.md §3",
        description=(
            "Flat-vector science: one focal object per frame, scale shifts "
            "instead of cuts, big graphic type."
        ),
        visual_grammar=_grammar(
            caption_template="documentary_lower",
            framing=(
                "One idea per frame, centred — a single focal object "
                "(planet, packet, brain, fridge, figure) at 35–70% of frame "
                "width, surrounded by 30–80% flat negative space; figures "
                "often cropped at the shoulders, waist or frame edge. Some "
                "frames fill edge-to-edge; others leave up to 80% empty "
                "around a tiny central object. Scale is the argument "
                "(object → planet → system)."
            ),
            text_placement=(
                "Burned-in type is a graphic object at the top or centre, "
                "in a coloured pill, ribbon, cloud or speech bubble — "
                "15–90% of frame width. A separate small auto-caption track "
                "sits at the bottom centre."
            ),
            text_size_pct=3.4,
            title_size_pct=8.0,  # P5: 3.4% is the small auto-caption track;
            # the watched title cards (first 2 s, huge graphic type in a
            # pill/ribbon/cloud) run ~8% of frame height.
            broll_rules=(
                "A diagram beat per claim — flat maps, cross-sections with "
                "parts exposed, magnifier circles, curved rotation arrows, "
                "dimension lines, counters, pill labels with leader lines. "
                "Two modes, both real: text-heavy diagrams or near-wordless "
                "scale."
            ),
            cut_rhythm_s="no hard cuts — zooming, panning and objects sliding in replace cuts; 2–4 diagram/scale beats per 70–82 s video",
            cuts_per_min="2–3",
            transitions="Scale shifts are the transitions — zooming, panning, objects sliding in. No fades, no wipes.",
            color_palette=(
                "One saturated ground colour per scene (pink, yellow, dark "
                "navy, purple, cyan) with a single complementary accent "
                "(magenta on cyan, yellow on purple, pink on dark navy). "
                "High figure-versus-ground contrast; data often encoded by "
                "colour alone. No teal-orange grade, no vignette."
            ),
            caption_notes=(
                "Burned-in type is a graphic object — huge bold rounded "
                "sans in a coloured pill, ribbon, cloud or speech bubble — "
                "not a caption track. A separate small auto-caption track "
                "(white bold, black outline, bottom centre) runs underneath "
                "for muted viewing. Text-heavy and near-wordless modes are "
                "both real."
            ),
            shot_hold_s="2–4 diagram/scale beats per video; each beat held long enough to read",
            zoom_rules="Zooming and panning ARE the edit — slow zoom chains between scales (person → organ → cell → molecule). Never a punch-in — it would break the calm.",
            sound=(
                "Calm narration, long sentences with pauses that let the idea "
                "land; music near-silent or absent."
            ),
            ending=(
                "Payoff image in the last 10–15% — the opening object "
                "returned at a new scale, shrunk to a dot, or replaced by an "
                "oversized object. No end card."
            ),
        ),
        prompt_block=(
            "VIDEO TEMPLATE — Science Documentary:\n"
            "GENERATE THIS VIDEO: vertical flat 2D vector cartoon "
            "animation — solid flat-colour shapes only, NOT "
            "photorealistic, NOT a 3D render, NOT photographic texture. "
            "SILENT — visuals only: no audio, no speech, no dialogue, no "
            "talking, no lip movement, no music, no sound effects. "
            "Narration and captions are added separately by our system, "
            "never by the generator. NO TEXT ON SCREEN — no captions, no titles, no words, no letters, no numbers as text, no lower-thirds, no watermarks; the image contains zero readable text. FRAMING: one idea per frame, centred — a single focal object "
            "(planet, packet, brain, fridge, figure) at 35–70% of frame "
            "width, surrounded by 30–80% flat negative space; figures are "
            "often cropped at the shoulders, waist or frame edge. Some "
            "frames fill edge-to-edge with a face, a map or cells; others "
            "leave up to 80% of the frame empty around a tiny central "
            "object. CAMERA: the cut is a scale shift, not an edit — "
            "zooming, panning, and objects sliding in replace hard cuts: "
            "person → organ → cell → molecule, object → planet → system, "
            "or the reverse. 2–4 diagram/scale beats per video. LOOK: flat "
            "2D vector cartoon — solid colour fields, simple flat "
            "shapes, no gradients except in title type and glow halos, "
            "no photographic texture, no realistic fire, plasma or "
            "skin — thin dark "
            "outlines only on figures, simple faces (dot eyes, small "
            "mouths, pink cheeks). Diagrams are drawn, not photographed: "
            "flat maps, cross-sections with parts exposed, magnifier "
            "circles, curved rotation arrows, dimension lines, counters, "
            "pill labels with leader lines. COLOUR: one saturated ground "
            "colour per scene (pink, yellow, dark navy, purple, cyan) "
            "with a single complementary accent (magenta on cyan, yellow "
            "on purple, pink on dark navy); high figure-versus-ground "
            "contrast, data often encoded by colour alone. RHYTHM: a huge "
            "title card in the first ~2 seconds, 2–4 diagram/scale beats "
            "in the middle, and a single payoff image in the last ~10–15% "
            "— usually the opening object returned at a new scale, shrunk "
            "to a dot, or replaced by an oversized object. The image is "
            "always in motion — a slow zoom, pan, or object slide in "
            "every beat; never hold a completely frozen still. TEXT: (added by our system afterwards, NOT by the generator): "
            "burned-in "
            "type is a graphic object, not a caption: huge bold rounded "
            "sans-serif, usually in a coloured pill, ribbon, cloud or "
            "speech bubble with a drop shadow, at the top or centre, "
            "15–90% of frame width. Two modes, both real: text- and "
            "number-heavy (tables, counters, pill lists) or near-wordless "
            "after the title, letting the image and scale do the work. A "
            "separate small auto-caption track sits at the bottom centre "
            "for muted viewing.\n"
            "SCRIPT: open with a huge title card in the first ~2 seconds "
            "naming the idea, then one object or fact, huge and simple — "
            "the image is the hook, so the first sentence must name "
            "something the viewer can picture clearly. Build by scale: "
            "start close, pull back to the system it lives in, then the "
            "bigger system. One mechanism per beat, explained with a "
            "concrete picture, not an abstraction. Land the payoff in the "
            "last 10–15% — the opening object returned at a new scale, "
            "shrunk to a dot, or replaced by something oversized. Long "
            "sentences with pauses are correct here; never write 1–3-word "
            "punch beats."
        ),
        pipeline=PipelineSettings(
            caption_template="documentary_lower",
            # Graphic title system (grammar title_size_pct=8.0):
            # number/title groups burn as documentary_title pills.
            secondary_caption_template="documentary_title",
            mpt_overrides={
                # Establishing hold ceiling; scale shifts, not cuts.
                "max_clip_duration": 6,
                "video_transition_mode": None,
                # Grammar: music near-silent or absent.
                "bgm_volume": 0.05,
            },
            pacing_niche="documentary",
            bpm_category="calm",
            hold_kind="establishing",
            render_style="moneyprinter",
        ),
    ),
    "motivation-style": VideoTemplate(
        key="motivation-style",
        name="Motivation",
        system="video-visuals.md §4",
        description=(
            "Talking-head punch: a cut on every idea, a finished payoff "
            "every few seconds, captions from frame one."
        ),
        visual_grammar=_grammar(
            caption_template="hormozi_observed",  # P5: watched default is
            # white bold lowercase with yellow reserved for money/quote —
            # hormozi_classic (all-caps, yellow-everywhere) contradicts it.
            framing=(
                "Speaker fills ≥60% of frame height, face to camera — "
                "tight close-up, medium desk shot, or full-body stage; "
                "dark high-contrast background, crushed blacks, warm skin "
                "tones, a desk or stage table across the bottom, a boom "
                "mic often in frame. Split-screen Q&A variant: two people "
                "side by side, speaker-change cuts."
            ),
            text_placement=(
                "Vertical centre to chest height, ~48–66% down the frame, "
                "floating over the speaker's chest — NOT the bottom."
            ),
            text_size_pct=5.2,
            broll_rules=(
                "100% face time — zero B-roll. Speech starts at 0.0 s; "
                "caption on screen from frame one, though captions can gap "
                "mid-video. The punch comes from the face, the hands and "
                "the caption swaps."
            ),
            cut_rhythm_s="every 1–3 s, on idea boundaries (never on a timer)",
            cuts_per_min="20–40",
            transitions="Hard cuts and jump cuts only (medium ↔ tight close-up, speaker-change cuts in Q&A). No fades.",
            color_palette=(
                "Dark background, crushed blacks, warm skin — the dark field "
                "makes white captions pop. High contrast; the set lighting is "
                "the grade. Stage backgrounds run purple or light blue/teal."
            ),
            caption_notes=(
                "Default: white bold LOWERCASE, 1–4 words/group, median 3; "
                "whole group swaps at once, NO karaoke; new group every "
                "~0.8–1.0 s; heavy drop shadow, no box. Yellow bold italic "
                "is reserved for money figures and quoted speech. Emphasis "
                "by extra-bold weight on a key word is common. Captions can "
                "gap — some frames have none."
            ),
            shot_hold_s="1–3 s per shot",
            zoom_rules=(
                "Punch-in 110–120% every 3–4 cuts — a single punch-in in "
                "most studio clips, tight↔medium jump cuts on idea "
                "boundaries. The frame never moves by a smooth zoom; some "
                "clips have no zoom at all."
            ),
            sound="Voice is the product — fast, confident, one idea per sentence. No music bed competing with the voice.",
            ending="Final aphorism lands on the tightest framing; studio clips build to one late payoff in the final ~10–15 seconds, then loop. No outro card.",
        ),
        prompt_block=(
            "VIDEO TEMPLATE — Motivation:\n"
            "GENERATE THIS VIDEO: vertical talking-head punch clip. SILENT — visuals only: this clip carries no audio from the generator — no speech, no dialogue, no music, no sound effects. The speaker may be shown speaking on camera, but the generator produces no sound; narration and captions are added separately by our system, never by the generator. NO TEXT ON SCREEN — no captions, no titles, no words, no letters, no numbers as text, no lower-thirds, no watermarks; the image contains zero readable text. FRAMING: "
            "the speaker fills at least 60% of frame height and dominates "
            "the frame, face to camera — tight close-up, medium desk shot, "
            "or full-body stage; a wooden desk or stage table across the "
            "bottom in seated clips, a boom mic often in frame. A "
            "split-screen Q&A variant puts two people side by side with "
            "speaker-change cuts. CAMERA: cuts and punch-ins only — the "
            "frame moves only by cut or punch-in, never by a smooth zoom. "
            "A single punch-in to 110–120% in most studio clips, "
            "tight↔medium jump cuts on idea boundaries, speaker-change cuts "
            "in Q&A; some clips have no zoom at all. LOOK: high contrast, "
            "dark background, crushed blacks, warm skin tones; the set "
            "lighting is the grade. Zero B-roll — 100% face time, plus "
            "hands and the mic; the punch comes from the face, the hands "
            "and the caption swaps. COLOUR: dark field, warm skin — the "
            "dark background makes white captions pop; stage backgrounds "
            "run near-black, purple, or light blue/teal. RHYTHM: a cut "
            "every 1–3 seconds on idea boundaries, never on a timer; one "
            "finished aphorism every 4 seconds. Studio clips build to one "
            "late payoff in the final ~10–15 seconds, then loop. TEXT: (added by our system afterwards, NOT by the generator): 1–4 "
            "words per caption group (median 3), the whole group swapping "
            "at once about every 0.8–1.0 seconds, white bold lowercase "
            "sans, heavy drop shadow, no box, centred on the speaker's "
            "chest about 48–66% down the frame. Yellow bold italic is "
            "reserved for money figures and quoted speech ONLY — never "
            "for ordinary emphasis; emphasis comes from extra-bold "
            "weight on a single key word. Captions "
            "can gap — some frames carry no caption at all. A red all-caps "
            "hook banner opens some clips. No outro card.\n"
            "SCRIPT: open with a provocative statement or question — a "
            "finished, quotable idea in the first line, never a greeting. "
            "Then one complete aphorism every 4 seconds: each beat "
            "self-contained, specific, usable (a number, a rule, a "
            "contradiction), not a platitude. Twelve beats in about 50 "
            "seconds is the density to aim for. No listicle cadence, no "
            "filler sentences between ideas. End on the strongest aphorism; "
            "no outro, no CTA card."
        ),
        pipeline=PipelineSettings(
            caption_template="hormozi_observed",
            mpt_overrides={
                "max_clip_duration": 3,
                "video_transition_mode": None,
                # Grammar: no music bed competing with the voice.
                "bgm_volume": 0.0,
            },
            pacing_niche="motivation",
            bpm_category="motivation",
            hold_kind="talking_head",
            render_style="moneyprinter",
        ),
    ),
    "finance-authority-style": VideoTemplate(
        key="finance-authority-style",
        name="Finance Authority",
        system="video-visuals.md §5",
        description=(
            "Calm finance explainer: the number is the hook, stills and "
            "archival footage, held long enough to read."
        ),
        visual_grammar=_grammar(
            caption_template="finance_lower",
            framing=(
                "Full-bleed stills and archival footage fill the frame — a "
                "cut-out portrait or product inside a headline card, or "
                "archival/news footage, sometimes letterboxed with a "
                "blurred fill. No presenter speaks to camera."
            ),
            text_placement=(
                "Bold condensed all-caps type, centred or lower-third, 1–3 "
                "words per line, changing with each narration phrase. The "
                "hook number is huge and centred; some videos carry no "
                "subtitles at all."
            ),
            text_size_pct=3.4,
            broll_rules=(
                "Stills and archival footage only — no presenter, no "
                "plotted data. One still or archival shot per claim; plain "
                "white cards for abstract ideas. Numbers appear as giant "
                "headline words or stay in the narration."
            ),
            cut_rhythm_s="every 3–6 s, tied to the narration; interview holds 20+ s",
            cuts_per_min="10–20",
            transitions="Hard cuts only. No fades, no slides.",
            color_palette=(
                "Muted, desaturated documentary palette — black, white, "
                "grey, warm browns, archival colour — with exactly one "
                "saturated accent reserved for the key word or number: red "
                "and gold, magenta, or bright green. Accurate colour "
                "matters: no creative grade."
            ),
            caption_notes=(
                "Two systems, both real: giant headline cards (bold "
                "condensed all-caps, yellow-on-black label bars, often no "
                "subtitles at all) or consistent white bold outlined "
                "captions with one green or yellow highlight word. Numbers "
                "are headlines or spoken only."
            ),
            shot_hold_s="3–6 s per shot; 20+ s on interview footage",
            zoom_rules="Slow Ken Burns zoom on stills, or native footage motion. No punch-ins, no zoom on the number.",
            sound=(
                "Measured narration, one idea per sentence; music 70–90 BPM "
                "lo-fi/piano, 18–20 dB under the voice, ducked."
            ),
            ending="Ends on the consequence (what the mechanism means), not a CTA card.",
        ),
        prompt_block=(
            "VIDEO TEMPLATE — Finance Authority:\n"
            "GENERATE THIS VIDEO: vertical calm finance explainer. SILENT — visuals only: no audio, no speech, no dialogue, no talking, no lip movement, no music, no sound effects. Narration and captions are added separately by our system, never by the generator. NO TEXT ON SCREEN — no captions, no titles, no words, no letters, no numbers as text, no lower-thirds, no watermarks; the image contains zero readable text. FRAMING: "
            "full-bleed stills and archival footage fill the frame — a "
            "cut-out portrait or product inside a headline card, or "
            "archival/news footage, sometimes letterboxed with a blurred "
            "fill. Backgrounds are still photographs or archival footage "
            "only — never a diagram, a data visualisation, or an "
            "infographic-style backdrop. No presenter ever speaks to "
            "camera. CAMERA: calm — "
            "still photos carry a slow Ken Burns zoom, and every still "
            "visibly zooms or pans — a still must never sit frozen; "
            "archival footage plays at natural speed; nothing whips, "
            "spins, or animates. "
            "No punch-ins on numbers. LOOK: muted, desaturated, "
            "documentary; accurate colour, no creative grade. The visual "
            "is stills and archival footage plus type. COLOUR: black, "
            "white, grey, warm browns, archival colour, with exactly one "
            "saturated accent reserved for the key word or number — red "
            "and gold, magenta, or bright green. RHYTHM: cuts tied to the "
            "narration, roughly every 3–6 seconds, each shot held long "
            "enough to read; the calmest holds run 20 seconds or more on "
            "interview footage. TEXT: (added by our system afterwards, NOT by the generator): numbers are a headline or a spoken "
            "line, never a data visualisation — huge and centred in bold "
            "condensed all-caps (\"$140 million\", \"108 DAYS\", \"99%\"), "
            "1–3 words per line, changing with each narration phrase, or "
            "not on screen at all. Two text systems, both real: giant "
            "headline cards with yellow-on-black label bars and no "
            "subtitles, or consistent white bold outlined captions with a "
            "single green or yellow highlight word — one highlight word "
            "per caption, in one colour only, never two highlighted "
            "words and never two highlight colours in the same caption. "
            "No lower-third name "
            "straps.\n"
            "SCRIPT: open with a scale fact — one number in the first line "
            "('$1', '3×', '$40,000 a year') that makes the story feel "
            "enormous. Then explain a specific mechanism, not just an "
            "outcome: how the money moves, who gets paid, what breaks. One "
            "claim per beat, and every claim checkable (a number, a date, a "
            "named company). End on the consequence: what happens next, in "
            "one sentence."
        ),
        pipeline=PipelineSettings(
            caption_template="finance_lower",
            # P5: the second half of the watched two-system burn — number
            # groups render as finance_headline cards, the rest stay on
            # the finance_lower caption track (see burn.py).
            secondary_caption_template="finance_headline",
            mpt_overrides={
                # Grammar cuts every 3-6 s (chart holds may run
                # longer on interview footage in the source system).
                "max_clip_duration": 6,
                "video_transition_mode": None,
                # Grammar: music 18-20 dB under the voice (~0.10-0.13).
                "bgm_volume": 0.11,
            },
            pacing_niche="finance",
            bpm_category="finance",
            hold_kind="chart",
            render_style="moneyprinter",
        ),
    ),
    "story-style": VideoTemplate(
        key="story-style",
        name="Storyteller",
        system="video-visuals.md §6",
        description=(
            "Evidence first: the document or footage fills the frame, long "
            "holds, calm narration."
        ),
        visual_grammar=_grammar(
            caption_template="story_serif",
            framing=(
                "The host fills the frame — medium close-up, "
                "head-and-shoulders, centred — against a plain wall or a "
                "full-frame still photograph as backdrop, changing once or "
                "twice per video. The evidence variant is a static "
                "interrogation-room shot, full-frame or in the middle band."
            ),
            text_placement=(
                "Bold condensed serif captions, lower-centre, 2–4 words per "
                "beat, white with the key word in orange, thick black "
                "outline. A smaller plain white line at the very bottom "
                "edge for conversions. Evidence photos labelled at the top "
                "in small white typewriter type."
            ),
            text_size_pct=5.8,
            broll_rules=(
                "~100% primary source (host take, footage, documents, "
                "photos), 0% stock. A clip goes where it proves something — "
                "never where it merely fills silence. Evidence arrives "
                "late, bookends the video, or lives in the backdrop."
            ),
            cut_rhythm_s="long holds — essentially one 2½–3-minute host take, or one 27–42-second CCTV shot, or stills held 10–15 s each",
            cuts_per_min="0–6",
            transitions="Hard cuts on new evidence only. No fades, no zooms-as-transitions, no camera movement at all.",
            color_palette=(
                "The footage's own colour, desaturated by age and source; "
                "dark, muted, archival — flat CCTV grey, faded snapshot "
                "colour, black-and-white print — against a bright, natural "
                "host. No grade, no glow, no punch."
            ),
            caption_notes=(
                "Bold condensed serif, white with the key word in orange, "
                "thick black outline, lower-centre, 2–4 words per beat; "
                "brief moments with no caption. A smaller plain white "
                "sans-serif line at the very bottom edge for conversions. "
                "Evidence labels in small white typewriter type at the top."
            ),
            shot_hold_s="2½–3-minute host take, or 27–42 s per CCTV shot, or 10–15 s per still",
            zoom_rules="The camera never moves — no pans, no tilts, no punch-ins. Emphasis comes from holding a frame, a lean-in or hand gesture, or a hard cut to a photo or document.",
            sound=(
                "One calm voice, continuous through the payoff — no music, "
                "no sound effects. Short sentences, unhurried. The "
                "stillness is visual, not audible."
            ),
            ending="The payoff line over the same evidence frame, held — or a long mugshot hold. No music swell, no zoom — the stillness IS the emphasis.",
        ),
        prompt_block=(
            "VIDEO TEMPLATE — Storyteller:\n"
            "GENERATE THIS VIDEO: vertical evidence-first story. SILENT — "
            "visuals only: this clip carries no audio from the generator "
            "— no speech, no dialogue, no music, no sound effects. The "
            "host may be shown speaking on camera, but the generator "
            "produces no sound; our narration (one continuous calm voice) "
            "and captions are added separately by our system, never by the "
            "generator. NO TEXT ON SCREEN — no captions, no titles, no "
            "words, no letters, no numbers as text, no lower-thirds, no "
            "watermarks; the image contains zero readable text. FRAMING: "
            "a single host, medium close-up, head-and-shoulders, centred, "
            "filling most of the frame — a plain wall or a full-frame "
            "still photograph as the backdrop, changing once or twice per "
            "video to set the scene. The evidence variant is "
            "interrogation-room footage: one static CCTV shot, flat grey, "
            "sometimes showing moiré and scanlines from a filmed screen. "
            "CAMERA: locked-off and static — no pans, no tilts, no "
            "punch-ins; the camera never moves. Movement is only the "
            "host's hands and head: a lean-in or a point is the emphasis "
            "beat. Emphasis otherwise comes from holding a frame or a hard "
            "cut to a photo or document. LOOK: the evidence fills the "
            "frame — a photo, a newspaper, a mugshot, an interrogation "
            "room — shown full-frame or in the middle band, ungraded and "
            "source-coloured: flat CCTV grey, faded snapshot colour, "
            "black-and-white print. Dark, muted source material against a "
            "bright, natural host. COLOUR: source colour, ungraded. "
            "RHYTHM: long holds, not fast cutting — essentially one "
            "2½–3-minute take from the host, or one 27–42-second CCTV "
            "shot, or a slideshow of stills held 10–15 seconds each. "
            "Evidence arrives late (last ~15%, scene then document), "
            "bookends the video (photo → host → photo), or never appears "
            "as a separate insert because the backdrop does it. TEXT: (added by our system afterwards, NOT by the generator): "
            "bold condensed serif captions, white with the key word in "
            "orange, thick black outline, lower-centre, 2–4 words per "
            "beat, with brief moments of no caption. A smaller plain white "
            "sans-serif line sits at the very bottom edge for conversions. "
            "Evidence photos are labelled at the top in small white "
            "typewriter type.\n"
            "SCRIPT: open on the host or the evidence — the first sentence "
            "names a specific document, recording, or moment (a date, a "
            "place, a name); never a greeting, never a summary of what the "
            "video will cover. Show-then-tell, three times: present one "
            "piece of evidence, let the viewer form a suspicion, then "
            "confirm or correct it. Short sentences; the voice stays "
            "continuous — the stillness is visual, not audible. Never "
            "sensationalise: a claim that cannot be sourced to the evidence "
            "named gets cut. End on the payoff line, held — one sentence "
            "that reframes everything before it."
        ),
        pipeline=PipelineSettings(
            caption_template="story_serif",
            mpt_overrides={
                # Long holds: emotional-hold ceiling (source stills
                # hold 10-15 s; segment clamp is the local limit).
                "max_clip_duration": 8,
                "video_transition_mode": None,
                # Grammar: no music, no sound effects.
                "bgm_volume": 0.0,
            },
            pacing_niche="history",
            bpm_category="story",
            hold_kind="emotional",
            render_style="moneyprinter",
        ),
    ),
}

# ---------------------------------------------------------------------------
# Validation — the registry self-checks on import and the tests re-check it.
# ---------------------------------------------------------------------------

#: Canned scripts used to render one real proof clip per template
#: (``scripts/render_video_template_proofs.py`` and the P4 tests).
#: Each must pass the MoneyPrinter §6.5 script gate (question/number hook,
#: quotable middle sentence, judge score >= 60) — verified by the tests.
CANNED_SCRIPTS: dict[str, dict] = {
    "zack-d-style": {
        "topic": "what if the Moon disappeared",
        "script": (
            "What would happen if the Moon vanished tonight?\n"
            "The tides would collapse within hours, and coastal cities would "
            "flood in 2026.\n"
            "Without the Moon, Earth would wobble and our seasons would break."
        ),
    },
    "crayo-style": {
        "topic": "why budgets fail",
        "script": (
            "Why do 9 out of 10 budgets fail in the first month?\n"
            "Most people track what they spent after the money is gone, and "
            "Houston banks counted it in 2026.\n"
            "Flip the order and the numbers finally add up for you."
        ),
    },
    "documentary-style": {
        "topic": "how the Moon shapes tides",
        "script": (
            "How does the Moon move an entire ocean?\n"
            "Its gravity pulls a bulge of water across the planet, and that "
            "bulge travels around Earth every single day.\n"
            "The Moon is drifting away 3.8 cm every year, so the tides are slowly changing."
        ),
    },
    "motivation-style": {
        "topic": "stop waiting to start",
        "script": (
            "What if waiting is the only thing standing between you and the life you want?\n"
            "Maria started with $20 and 10 minutes a day in January 2026.\n"
            "Twelve months later she had saved $2,400 and finished the course."
        ),
    },
    "finance-authority-style": {
        "topic": "how one company bought an empire for $1",
        "script": (
            "How did one man buy the world's most expensive empire for $1?\n"
            "He bought the debt, not the company, and the banks paid him to take it in 1984.\n"
            "The deal worked because the debt was worth less than the brands it controlled."
        ),
    },
    "story-style": {
        "topic": "the interrogation that changed everything",
        "script": (
            "What did Detective Ruiz notice in the first three minutes of the tape?\n"
            "The suspect answered every question except one, and the pause lasted 11 seconds.\n"
            "That silence told the room more than any answer ever could."
        ),
    },
}


def validate_mpt_overrides(overrides: dict) -> dict:
    """Check MoneyPrinter overrides: known MPT keys AND honoured here.

    Raises ``ValueError`` naming the bad key. A key that exists in
    ``MPT_DEFAULTS`` but is not honoured by this render path (e.g.
    ``font_size`` — the caption template owns it) is rejected rather
    than recorded and silently ignored.
    """
    overrides = dict(overrides or {})
    for key, value in overrides.items():
        if key not in MPT_DEFAULTS:
            raise ValueError(
                f"Unknown MoneyPrinter override {key!r}. Known keys: "
                f"{', '.join(sorted(MPT_DEFAULTS))}"
            )
        if key not in HONOURED_MPT_OVERRIDE_KEYS:
            raise ValueError(
                f"MoneyPrinter override {key!r} is known but NOT honoured by "
                "this render path (the caption template / pipeline owns it) — "
                "remove it instead of recording a setting that never applies."
            )
    if "max_clip_duration" in overrides:
        value = overrides["max_clip_duration"]
        if not isinstance(value, (int, float)) or not 1 <= float(value) <= 12:
            raise ValueError("max_clip_duration override must be 1–12 seconds")
    if "video_transition_mode" in overrides:
        if overrides["video_transition_mode"] not in (None, "ZoomIn"):
            raise ValueError(
                "video_transition_mode override must be None (hard cuts) or 'ZoomIn'"
            )
    if "bgm_volume" in overrides:
        value = overrides["bgm_volume"]
        if not isinstance(value, (int, float)) or not 0 <= float(value) <= 1:
            raise ValueError("bgm_volume override must be 0–1")
    return overrides


def validate_video_template(template: VideoTemplate) -> list[str]:
    """Return a list of problems with one template (empty = valid)."""
    problems: list[str] = []
    grammar = template.visual_grammar
    pipeline = template.pipeline
    if not template.prompt_block.strip():
        problems.append("prompt_block is empty")
    if "VIDEO TEMPLATE" not in template.prompt_block:
        problems.append("prompt_block does not carry the VIDEO TEMPLATE header")
    if grammar.caption_template not in CAPTION_TEMPLATES:
        problems.append(f"unknown caption template {grammar.caption_template!r}")
    if pipeline.caption_template not in CAPTION_TEMPLATES:
        problems.append(f"unknown pipeline caption template {pipeline.caption_template!r}")
    if pipeline.secondary_caption_template is not None and pipeline.secondary_caption_template not in CAPTION_TEMPLATES:
        problems.append(f"unknown secondary caption template {pipeline.secondary_caption_template!r}")
    if grammar.caption_template != pipeline.caption_template:
        problems.append(
            "visual_grammar.caption_template != pipeline.caption_template "
            f"({grammar.caption_template!r} vs {pipeline.caption_template!r})"
        )
    if not 1.0 <= grammar.text_size_pct <= 10.0:
        problems.append(f"text_size_pct {grammar.text_size_pct} outside 1–10% of frame height")
    if grammar.title_size_pct is not None and not 1.0 <= grammar.title_size_pct <= 15.0:
        problems.append(f"title_size_pct {grammar.title_size_pct} outside 1–15% of frame height")
    if pipeline.pacing_niche not in PACING_NICHES:
        problems.append(f"unknown pacing niche {pipeline.pacing_niche!r}")
    if pipeline.bpm_category not in BPM_BY_CATEGORY:
        problems.append(f"unknown BPM category {pipeline.bpm_category!r}")
    if pipeline.hold_kind not in HOLD_TABLE:
        problems.append(f"unknown hold kind {pipeline.hold_kind!r}")
    if pipeline.render_style not in ("classic", "moneyprinter"):
        problems.append(f"unknown render_style {pipeline.render_style!r}")
    if pipeline.captions_mode not in ("captions", "none"):
        problems.append(f"unknown captions_mode {pipeline.captions_mode!r}")
    try:
        validate_mpt_overrides(pipeline.mpt_overrides)
    except ValueError as exc:
        problems.append(str(exc))
    if template.key not in CANNED_SCRIPTS:
        problems.append("no canned script for proof render")
    return problems


# Fail fast on import: a broken template must never ship silently.
for _key, _tpl in VIDEO_TEMPLATES.items():
    _problems = validate_video_template(_tpl)
    if _problems:
        raise ValueError(f"Video template {_key!r} is invalid: {'; '.join(_problems)}")


def get_video_template(key: str) -> VideoTemplate:
    """Return a template by key, raising a clear error for unknown keys."""
    try:
        return VIDEO_TEMPLATES[key]
    except KeyError as exc:
        raise ValueError(
            f"Unknown video template {key!r}. Available: "
            f"{', '.join(VIDEO_TEMPLATES)}"
        ) from exc


def resolve_video_template(key: str | None) -> VideoTemplate:
    """Resolve an explicitly chosen template key.

    ``None``/empty raises ``ValueError`` — there is no silent default:
    the caller (or the user in the Studio picker) must pick a template,
    and the video flow must say which one it will use. Unknown keys
    raise ``ValueError`` (HTTP 400 at the route) — they never silently
    fall back to a different look.
    """
    if not (key or "").strip():
        raise ValueError(
            "Pick a video template — no default is applied. Available: "
            f"{', '.join(VIDEO_TEMPLATES)}"
        )
    return get_video_template(key.strip())


def list_video_templates() -> list[dict]:
    """Registry entries for the API / UI (metadata + thumbnail URL)."""
    out = []
    for key, tpl in VIDEO_TEMPLATES.items():
        out.append({
            "key": tpl.key,
            "name": tpl.name,
            "system": tpl.system,
            "description": tpl.description,
            "default": key == DEFAULT_VIDEO_TEMPLATE,
            "visual_grammar": tpl.visual_grammar.model_dump(),
            "pipeline": tpl.pipeline.model_dump(),
            "thumbnail_url": f"/templates/video/{key}/thumbnail",
            "thumbnail_exists": thumbnail_path(key).is_file(),
        })
    return out


def thumbnail_path(key: str) -> Path:
    """Committed thumbnail for a template: a real frame from its proof render."""
    return THUMBNAILS_DIR / f"{key}.jpg"


def extract_thumbnail_frame(video_path: str | Path, out_path: str | Path, *,
                            at_s: float = 1.5, width: int = 540) -> Path:
    """Extract one frame from a rendered clip as the template thumbnail.

    Frame at ``at_s`` (clamped to half the clip duration), scaled to
    9:16 ``width``×``width*16/9``. Raises RuntimeError on ffmpeg failure.
    """
    from backend.captions.burn import probe_duration

    video_path = Path(video_path)
    out_path = Path(out_path)
    duration = probe_duration(video_path)
    at = min(max(0.1, float(at_s)), max(0.1, duration / 2))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    height = width * 16 // 9
    cmd = [
        "ffmpeg", "-y", "-ss", f"{at:.2f}", "-i", str(video_path),
        "-frames:v", "1", "-vf", f"scale={width}:{height}",
        str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed extracting thumbnail frame: "
            f"{(result.stderr or '').strip()[-800:]}"
        )
    return out_path


def render_template_clip(
    *,
    key: str,
    script: str | None = None,
    topic: str | None = None,
    out_dir: str | Path | None = None,
    job_id: str | None = None,
    narration_audio: str | Path | None = None,
    kokoro_base_url: str | None = None,
    caption_override=None,
    db=None,
    user_id: int | None = None,
    language: str | None = None,
    agent=None,
    page=None,
) -> dict:
    """Render one real clip with a template's pipeline settings.

    Canned script + real Kokoro TTS (or caller-supplied narration audio):
    the script is never faked and the voice is never synthesised silence.
    The template's caption template, hold kind, MPT overrides and BPM
    category are applied to the render; the edit report records them.
    Returns the render dict plus ``video_template`` and ``thumbnail_path``.
    """
    import uuid

    from backend.video_pipeline.moneyprinter import (
        render_mpt_style_video,
        strip_prosody_tags,
    )

    tpl = resolve_video_template(key)
    canned = CANNED_SCRIPTS[tpl.key]
    script = (script or canned["script"]).strip()
    topic = (topic or canned["topic"]).strip()
    job_id = job_id or uuid.uuid4().hex[:12]
    out_dir = Path(out_dir or Path(__file__).resolve().parents[2] / "media"
                   / "video_templates" / tpl.key / job_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    if narration_audio:
        audio_path = Path(narration_audio)
        if not audio_path.is_file():
            raise RuntimeError(f"Narration audio not found: {audio_path}")
    else:
        from backend.video_pipeline.moneyprinter import _kokoro_speak

        audio_path = _kokoro_speak(
            strip_prosody_tags(script), out_dir / "narration.wav",
            voice="af_heart", base_url=kokoro_base_url,
        )

    # Visual layer: gateway scene image (free) -> local motion art ->
    # honest fail. Never the old solid-colour base segments.
    from backend.video_pipeline.visuals import (
        assert_visual_layer,
        build_visual_segments,
        visual_source_summary,
    )

    media_clips = build_visual_segments(
        script, out_dir, topic=topic, template_key=tpl.key,
        db=db, user_id=user_id,
    )
    result = render_mpt_style_video(
        script=script,
        topic=topic,
        category=tpl.pipeline.bpm_category,
        media_clips=media_clips,
        narration_audio=audio_path,
        template_key=tpl.pipeline.caption_template,
        secondary_template_key=tpl.pipeline.secondary_caption_template,
        captions_mode=tpl.pipeline.captions_mode,
        out_dir=out_dir,
        job_id=job_id,
        mpt_overrides=tpl.pipeline.mpt_overrides,
        hold_kind=tpl.pipeline.hold_kind,
        video_template=tpl.key,
        caption_override=caption_override,
        language=language, agent=agent, page=page,
    )
    # QA gate: a caption-only/blank finished video raises here instead
    # of being returned as a usable render.
    visual_qa = assert_visual_layer(result["video_path"])
    thumb = extract_thumbnail_frame(
        result["video_path"], out_dir / "thumbnail.jpg")
    return {
        **result,
        "video_template": tpl.key,
        "thumbnail_path": str(thumb),
        "visual_qa": visual_qa,
        **visual_source_summary(media_clips),
    }


__all__ = [
    "DEFAULT_VIDEO_TEMPLATE",
    "HONOURED_MPT_OVERRIDE_KEYS",
    "PACING_NICHES",
    "VIDEO_TEMPLATES",
    "CANNED_SCRIPTS",
    "THUMBNAILS_DIR",
    "VideoTemplate",
    "VisualGrammar",
    "PipelineSettings",
    "get_video_template",
    "resolve_video_template",
    "list_video_templates",
    "thumbnail_path",
    "extract_thumbnail_frame",
    "render_template_clip",
    "validate_mpt_overrides",
    "validate_video_template",
]
