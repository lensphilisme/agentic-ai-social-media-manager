# Template Bank

22 templates for quote-with-text posts. Quote-with-text posts are **always**
template PNGs — never AI-generated images (`backend/media_engine/ai_image.py`
still refuses quote kinds). Every template renders in **both** engines —
Pillow (`backend/media_engine/providers/phase2_templates.py`) and Satori
(`frontend/web/src/app/api/templates/route.ts`) — from the same id, same
canvas, same palette. No template is single-engine.

Design source: `docs/DESIGN-SPECS.md` (cited per template below as §N).
The six Phase 2 ids (`quote`, `x_post`, `bold_type`, `minimal`,
`news_headline`, `story_9_16`) are stable — the adapt step and tests depend
on them.

## All templates

| id | Family | Canvas | Form | Fonts | Default palette (bg / text / accent) | When to use it | Spec |
|---|---|---|---|---|---|---|---|
| `quote` | serif_quote | 1080×1080 | quote_image | serif, sans | #0B0F0E / #F7F4EC / #00D09E | Big serif quote, dark card | §11 pattern 4 |
| `x_post` | x_style | 1200×675 | quote_image | sans, inter | #000000 / #E7E9EA / #1D9BF0 | Dark X screenshot card | §9 |
| `bold_type` | bold_typography | 1080×1080 | quote_image | grotesque_black, sans | #E8A020 / #0B0F0E / #0B0F0E | Huge bold type, one short line | §3a display |
| `minimal` | minimal | 1080×1080 | quote_image | serif, sans | #F7F4EC / #0B0F0E / #00D09E | Small centred serif, lots of air | §11 pattern 4 (minimal) |
| `news_headline` | news_headline | 1080×1080 | quote_image | serif, sans | #0B0F0E / #F7F4EC / #00D09E | Kicker + big serif headline | §6a news |
| `story_9_16` | story | 1080×1920 | story | serif, sans | #0B0F0E / #F7F4EC / #00D09E | Vertical story, centred text | §8 |
| `minimal_dark` | minimal | 1080×1080 | quote_image | serif, sans | #0B0F0E / #F7F4EC / #00D09E | Minimal, inverted (white on black) | §5 safe pair |
| `minimal_white` | minimal | 1080×1080 | quote_image | serif, sans | #FFFFFF / #0B0F0E / #00D09E | Minimal on pure white | §5 safe pair |
| `serif_quote` | serif_quote | 1080×1080 | quote_image | serif2, sans | #F7F4EC / #0B0F0E / #E8A020 | Classic quote card, giant “ mark, author | §11 pattern 4 |
| `portrait_quote` | serif_quote | 1080×1350 | quote_image | serif, sans | #0B0F0E / #F7F4EC / #00D09E | Serif quote on 4:5 portrait (most feed space) | §1 IG portrait |
| `x_post_light` | x_style | 1200×675 | quote_image | sans, inter | #FFFFFF / #0F1419 / #1D9BF0 | Light X screenshot card | §9 light variant |
| `x_post_square` | x_style | 1080×1080 | quote_image | sans, inter | #000000 / #E7E9EA / #1D9BF0 | X card on the square IG canvas | §9 square variant |
| `gradient_bar` | gradient_bar | 1080×1080 | quote_image | grotesque_black, sans | #F7F4EC / #0B0F0E / #00D09E | Left-edge vertical gradient bar + headline | §11 pattern 1 |
| `gradient_top_bar` | gradient_bar | 1080×1080 | quote_image | grotesque_black, sans | #0B0F0E / #F7F4EC / #E8A020 | Full-width gradient bar, announcement | §11 pattern 1 |
| `stat_card` | stat_card | 1080×1080 | quote_image | grotesque_black, sans | #0B0F0E / #F7F4EC / #FFD60A | One enormous number + label + support + source | §11 pattern 2 |
| `question_card` | question_poll | 1080×1080 | quote_image | grotesque_black, sans | #F7F4EC / #0B0F0E / #1D9BF0 | Question + 2–4 answer rows with letter chips | §11 pattern 3 |
| `question_binary` | question_poll | 1080×1080 | quote_image | grotesque_black, sans | #0B0F0E / #F7F4EC / #00D09E | This/That split, two halves, two colours | §11 pattern 3 |
| `carousel_cover` | carousel | 1080×1350 | quote_image | grotesque_black, sans | #0B0F0E / #F7F4EC / #00D09E | Carousel slide 1: hook + "Swipe →" + 1/N | §7 cover |
| `carousel_body` | carousel | 1080×1350 | quote_image | grotesque_black, sans | #F7F4EC / #0B0F0E / #00D09E | Carousel body: one idea, heading + 1–2 sentences | §7 body |
| `carousel_end` | carousel | 1080×1350 | quote_image | grotesque_black, sans | #0B0F0E / #F7F4EC / #E8A020 | Carousel last slide: one clear ask | §7 end/CTA |
| `mono_type` | bold_typography | 1080×1080 | quote_image | mono, mono_bold | #F7F4EC / #0B0F0E / #00D09E | Typewriter mono, left-aligned, cursor block | §3e (max 2 faces) |
| `story_headline` | story | 1080×1920 | story | grotesque_black, sans | #0B0F0E / #F7F4EC / #00D09E | Story headline in the top third of the safe zone | §8 |

Font keys map to files in `backend/media_engine/fonts/` (see §Fonts):
`serif` = Playfair Display, `sans` = Montserrat, `condensed` = Oswald,
`hand` = Caveat, `grotesque` = Archivo, `grotesque_black` = Archivo Black,
`inter` = Inter, `mono`/`mono_bold` = IBM Plex Mono, `serif2` = Source Serif 4.

### X-card fix (was below spec)

`render_x_post_template` previously used a 24 px display-name font; §9
requires 30–34 px at 1200 wide. It now uses name **32 px**, handle **27 px**,
body **32 px**, avatar **80 px** diameter (spec: 72–96 px). The Satori twin
was fixed the same way (was 24/20/30 px).

### Carousel family

One family, three slide roles, all 1080×1350 (one shape per carousel, §1).
Render the set in Python:

```python
from backend.media_engine.providers.phase2_templates import render_carousel_set
slides = render_carousel_set(
    title="7 budget meals under $5",
    items=[{"heading": "Meal 1", "body": "Rice, beans, and one good sauce."}, ...],
    cta="Save this for later.",
)  # [cover, body, body, ..., end]
```

Or via the API: `GET /templates/carousel/set?title=…&items=A|B&cta=…`
returns the slide ids, roles, sizes and preview URLs. The registry marks
each member with `is_carousel_family: true`, `family: "carousel"`,
`slide_role: cover|body|end`, and `carousel_set: [cover, body, end]`.
Cover rules (§7): 5–10 words, swipe cue, progress bar, slide count.
Body rules: one idea per slide, heading/body/number in the same spot every
slide. End rule: one ask only.

**P2 full set** (`backend/orchestrator/carousel.py:build_carousel`,
`render_carousel_full_set` in `phase2_templates.py`): cover →
second-hook → stake/problem → one body slide per idea → proof/payoff →
summary (all steps, watermarked) → end with exactly one keyword CTA
(`Comment 'KEYWORD' and I'll DM you the guide`). The second-hook,
stake, proof and summary roles all render through `carousel_body` —
no new template ids, one visual system. Slide counts: 5–7 general,
8–10 educational, 9–12 tutorials (6 + len(ideas), trimmed to the cap).
Cover hooks come from 6 formulas in
`backend/orchestrator/carousel_hooks.py` (H-01, H-02, H-04, H-05, H-10,
H-13), each validated to 5–10 words. `GET /templates/carousel/set`
accepts `style` (+ `keyword`, `hook_formula`) to build the full set;
without `style` it renders the original cover+body+end set.

### Template-specific parameters

Passed as `**kwargs` to `render_template(id, text=..., **kwargs)` (Pillow)
or JSON fields to `POST /api/templates` (Satori):

| Parameter | Templates | Meaning |
|---|---|---|
| `attribution` | quote, serif_quote, portrait_quote | Author line after the quote |
| `display_name`, `handle` | x_post*, story_9_16 | X-card identity / story footer |
| `verified` | x_post* (Satori) | Blue check next to the name |
| `engagement` | x_post* (Pillow) | `{"replies": n, "reposts": n, "likes": n}` — compact counts (1.2K); only shown when supplied, never invented |
| `kicker` | news_headline | Eyebrow text above the headline |
| `label`, `support`, `source` | stat_card | `text` IS the number; label under it, one support line, source line at the bottom. **Guardrail (§11 pattern 2): the number must be true and sourced — always pass `source` for external data.** |
| `options` / `choices` | question_card, question_binary | List of 2–4 (card) or 2 (binary) answer strings |
| `body`, `subtext` | gradient_*, story_headline, carousel_body | Support copy under the headline |
| `slide_number`, `total_slides` | carousel_* | Page number / slide count (cover shows `1/N`) |
| `accent2` | gradient_*, question_binary | Second stop of the gradient / second half colour |

## Colours — settable per render

Every template takes `background`, `text_color` and `accent` (hex
`#RRGGBB` or RGB tuple) per render; unset values fall back to the
template's palette above. The preview endpoint accepts the same three as
query params (`/templates/{id}/preview?background=…&text_color=…&accent=…`).

Per-influencer defaults live on the Agent model as `template_colors`
(`{"background": …, "text": …, "accent": …}`) and are applied by the adapt
step via `style_kwargs_for_agent(agent)` — see `backend/orchestrator/graph_v2.py`
(adapt node) and `backend/api/routes/manual.py`. Empty `template_colors`
means "each template's own palette". The influencer API accepts/persists
`template_colors` on create and PATCH.

Contrast (§5, WCAG AA): every default palette's text/background pair is
≥ 4.5:1, verified in code (`backend/tests/test_template_bank.py`,
`contrast_ratio` in `render_common.py`). Accent colours are for large text
and decoration only — an accent that passes 3:1 at headline size usually
fails 4.5:1 at body size, so keep accents out of small text. Callers who
override colours own the contrast check for their override.

## Watermark

Per-influencer watermark (DESIGN-SPECS §6b), on template PNGs **and** on
burned-in video captions:

- **PNGs:** `render_template(..., watermark_text="@anna",
  watermark_enabled=True, watermark_position="bottom-right",
  watermark_opacity=0.5, watermark_logo="/path/to/logo.png")`.
  Default: ON iff a watermark text is supplied (an explicit `True` + a
  `handle` kwarg watermarks with the handle). Position default
  **bottom-right**; **bottom-centre** for quotes/stories. Size 3–5% of
  image width, opacity 40–60% (default 50%), margin 2–3% of width.
  Story watermarks sit bottom-centre above the 340 px reply-bar reserve.
- **Agent defaults:** `watermark_enabled` (default **True**),
  `watermark_text` (falls back to `persona["username"]`, then `@<name>`),
  `watermark_position` (default `bottom-right`), `watermark_logo`
  (optional local image path, pasted beside the handle). Settable via the
  influencer API (create + PATCH; position validated to the five positions).
  The adapt step passes them on every render, so adapted assets are
  watermarked by default; `watermark_enabled=False` renders clean.
- **Video captions:** `CaptionStyle(watermark_text="@anna",
  watermark_enabled=True, watermark_position="bottom-right")` adds an
  FFmpeg `drawtext` overlay in `backend/captions/burn.py`
  (`watermark_filter()`; font Montserrat, size 3.7% of video width,
  `white@0.5`). Empty text or `watermark_enabled=False` adds nothing.
  The caption text itself is unaffected.

Tests prove both directions on pixels: watermark ON changes the watermark
region, OFF renders byte-identical to a plain render
(`backend/tests/test_template_bank.py`, WatermarkTests +
CaptionWatermarkTests).

## Fonts — bundled locally, no network at render time

All fonts are SIL Open Font License 1.1, bundled in
`backend/media_engine/fonts/` (Pillow) and `frontend/web/public/fonts/`
(Satori), with a per-font README in the backend dir. Fetched 2026-11-29
from the google/fonts GitHub repo (`main` branch; repo HEAD at check time
`5026800714d07231937d92eb4cceabf06e05d74e`). Nothing is hotlinked at
render time; the test suite renders with the network blocked.

| Font | File(s) | Licence | Source |
|---|---|---|---|
| Playfair Display | `PlayfairDisplay.ttf` (variable wght) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/playfairdisplay |
| Montserrat | `Montserrat.ttf` (variable wght) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/montserrat |
| Oswald | `Oswald.ttf` (variable wght) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/oswald |
| Caveat | `Caveat.ttf` (variable wght) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/caveat |
| Archivo | `Archivo[wdth,wght].ttf` (variable wght 100–900, wdth 62–125) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/archivo |
| Archivo Black | `ArchivoBlack-Regular.ttf` (static) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/archivoblack |
| Inter | `Inter[opsz,wght].ttf` (variable opsz 14–32, wght 100–900) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/inter |
| IBM Plex Mono | `IBMPlexMono-Regular.ttf`, `IBMPlexMono-Bold.ttf` (static) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/ibmplexmono |
| Source Serif 4 | `SourceSerif4[opsz,wght].ttf`, `SourceSerif4-Italic[opsz,wght].ttf` (variable) | OFL-1.1 | https://github.com/google/fonts/tree/main/ofl/sourceserif4 |
| DejaVu Sans (+ Bold) | `DejaVuSans.ttf`, `DejaVuSans-Bold.ttf` (frontend only, fallback) | Bitstream Vera licence (free) | vendored in Phase 2 |

### Variable-font gotcha (found during this build)

Variable fonts do **not** all default to Regular: Montserrat's default
`wght` axis is **100 (Thin)**, so an unset weight renders hairline text.
Pillow pins the axis explicitly — `render_common._bundled_font` always
sets `wght` (400 unless a weight is asked for). Satori cannot set variation
axes, so the Satori route uses **Inter** (default wght 400) as its body
face instead of Montserrat; Montserrat stays registered but is not used
as a primary face. If a new variable font is added, check its default
`wght` before using it unweighted in either renderer.

## Registry + API

`GET /templates` — every entry carries `id`, `name`, `size`, `form`,
`description`, `family`, `fonts`, `palette`, `preview_text`, `engines`
(`["pillow", "satori"]`), `is_carousel_family`, `carousel_set`,
`slide_role`, `spec_ref`, `preview_url`.

`GET /templates/{id}/preview` — real PNG (Pillow). Optional query params:
`text`, `background`, `text_color`, `accent`, `watermark`,
`watermark_enabled`, `watermark_position`. Unknown id → 400.

`GET /templates/carousel/set` — see §Carousel family.

`POST /api/templates` (frontend, Satori) — same 22 ids (`x_post` accepted
as an alias for `x-post`), same colour/watermark fields as JSON, PNG or
SVG (`?format=svg`).

The frontend Templates page (`(panel)/templates/page.tsx`) lists all 22
with live previews, family/form/size, palette swatches, font list, engine
badges and the DESIGN-SPECS reference per template.

## Tests

`backend/tests/test_template_bank.py` (31 tests): every template renders
a real PNG at its registry size; registry metadata completeness; default
palettes pass WCAG AA; fonts resolve from local files; rendering works
with the network blocked; X-card name/avatar sizes; watermark ON/OFF on
pixels (incl. story bottom-centre); colours settable per render; carousel
set + registry family; per-influencer `template_colors`/watermark
persistence and `style_kwargs_for_agent`; `pick_template` picks the new
bank templates; caption watermark filter + a real FFmpeg burn with and
without watermark. Run with the full suite:

```
.venv/bin/python -m unittest discover -s backend/tests
```

## Known limitations

- Satori and Pillow use the same ids/palettes/canvases, but the faces
  differ slightly by design: Satori body text is Inter (see the
  variable-font gotcha), Pillow body text is Montserrat at wght 400.
  Layouts match; glyph shapes do not pixel-match.
- Satori `linear-gradient` is used for the gradient-bar templates; if a
  future Satori upgrade drops gradient support, those two templates will
  need a solid-bar fallback.
- The watermark logo path must be a local file the backend can read;
  there is no logo upload endpoint yet — set `watermark_logo` to a path
  under the media dir.
- Attribution integrity (§6a): the templates render whatever attribution
  string they are given. They must not auto-attach a famous name to a
  generated line — callers must verify attribution before passing it.
