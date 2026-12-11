# Caption styles — user overrides on top of AI/template defaults

The AI (video template + caption engine) picks every caption style by
default. The user can override exactly the fields they care about —
font, size, fill, stroke, highlight, gradients — per video template,
and the override wins for those fields only. Everything else stays
exactly what the template chose. "Reset to AI default" removes the
override for that template and the template's own style comes back.

## 1. The style model

### What the AI picks by default

Each video template maps to one caption template (`backend/captions/ass_templates.py`),
which fixes the font, size, colours, stroke, position and keyword mode:

| Video template | Caption template | Font | Fill | Keyword highlight | Stroke | Size |
|---|---|---|---|---|---|---|
| What-If | `bold_pop` | Anton | #FFFFFF | #FFE500 | #000000 5px | 6.2% |
| Faceless Short | `karaoke_fill` | Anton | #FFFFFF | #31E981 | #000000 4px | 5.8% |
| Science Documentary | `clean_lower` | Inter | #FFFFFF | — (none) | #000000 2px | 3.4% |
| Motivation | `hormozi_observed` | Archivo Black | #FFFFFF | #FFEB00 | #000000 5px | 5.2% |
| Finance Authority | `clean_lower` | Inter | #FFFFFF | — (none) | #000000 2px | 3.4% |
| Storyteller | `karaoke_fill` | Anton | #FFFFFF | #31E981 | #000000 4px | 5.8% |

> Visual Comedy (`bold_pop`, same row as What-If) was removed 2026-12-01 — see `docs/VIDEO-TEST.md`.

Size is a ratio of the video height (6.2% of 1920px ≈ 119px at 1080×1920).
The global caption default is `hormozi_observed` (Motivation's style).

The keyword highlight is the one word per caption group shown in a
second colour. The engine picks it per beat, in this order
(`backend/captions/ass_templates.py: pick_keyword`):

1. numbers / money (`$40,000`, `3x`, `19%`) — always first;
2. named entities (people, places, brands — `Moon`, `Tesla`);
3. emphasis words (the template's emphasis lexicon);
4. longest content word.

The user never picks the word — the engine still does. The user picks
the colour that word is shown in.

### The override

`CaptionStyleOverride` (`backend/captions/style_override.py`). Every
field is optional; an unset field keeps the template default:

| Field | Type | Notes |
|---|---|---|
| `font_family` | string | Must be a registered family (see §2); unknown → 400 naming the families that exist |
| `size_scale` | 0.5–2.0 | Multiplies the template size (1.5 = 50% bigger) |
| `fill` | `#RRGGBB` | Main caption colour |
| `stroke` | `#RRGGBB` | Outline colour |
| `stroke_width` | 0–12 px | 0 = no outline |
| `highlight` | `#RRGGBB` | Keyword-word colour |
| `fill_gradient` | `GradientSpec` | Two colours + direction (see §3) |
| `stroke_gradient` | `GradientSpec` | Gradient on the outline ring |

`GradientSpec`: `enabled`, `color1`, `color2`, `direction`
(`vertical` | `horizontal` | `diagonal`). A disabled or empty
gradient is the same as no gradient.

`apply_override(template, override)` returns a copy of the template
with only the set fields changed. An empty override is a no-op — the
AI default applies whole.

### Storage

Overrides live on the influencer, in `Agent.caption_styles` (JSON
column; migration in `backend/db/migrate.py`, after `template_colors`):

```json
{
  "default": {"highlight": "#31E981"},
  "zack-d-style": {"font_family": "Bebas Neue", "size_scale": 1.2}
}
```

Keys are `"default"` (applies to every template that has no entry of
its own) or a video-template key. Resolution
(`resolve_caption_styles` / `override_for_template`): the template's
own entry wins, else `"default"`, else nothing. Reset = PATCH the
influencer with that key removed (an empty-dict entry is dropped).

There is no global store: the Templates page edits an influencer's
styles (pick the influencer first), and the influencer editor edits
the same record. Both use the same component.

### API

- `GET /captions/fonts` — registered families.
- `POST /captions/fonts` `{"name": "Bebas Neue"}` — add a Google Font (§2). 400 on unknown family / non-OFL / failed download.
- `POST /captions/styles/preview` `{"video_template": "zack-d-style", "override": {...}, "text": "..."}` (or `caption_template`) — 1080×1920 PNG of the sample text in the effective style. 400 on a bad override.
- `GET /influencers/{id}/caption-styles` — per template: `default`, `override` (or null), `effective`, `overridden`. The editor never re-implements resolution.
- `PATCH /influencers/{id}` `{"caption_styles": {...}}` — validated; unknown template keys and bad values are 400.

`CaptionStyle.caption_override` is threaded through every render path
(`generate_ai_video` resolves it once from `agent.caption_styles` and
passes it to the classic burn, the MoneyPrinter burn and the AI-video
burn-in; `render_mpt_style_video` and `render_template_clip` accept
it too). No-key error paths are unchanged — a missing LLM/engine key
still fails with a clear 400 before any render starts.

## 2. Fonts — free Google Fonts only

Registered families live in `backend/media_engine/fonts/` and
`frontend/web/public/fonts/` (the same files feed ASS burn-in via
`fontsdir`, Pillow, and Satori). `backend/captions/fonts.py` parses
each TTF's `name` table directly (no fontTools dependency) and returns
one entry per family, Regular preferred over Bold/Italic.

Bundled (all OFL-1.1): Anton, Archivo, Archivo Black, Caveat,
IBM Plex Mono, Inter, Montserrat, Oswald, Playfair Display,
Source Serif 4 — plus **Bebas Neue**, added 2026-11-30 via the API as
the first proof of the add path.

**Add a Google Font** (`POST /captions/fonts`, `add_google_font`):
by family name. It fetches `ofl/<dir>/METADATA.pb` from the
google/fonts GitHub repo, refuses any licence that is not OFL,
downloads the Regular file, verifies the magic bytes and that the
parsed family name matches, saves it to both font dirs, and appends a
record to `backend/media_engine/fonts/README.md`. A name that does
not exist, a non-OFL licence, or a failed download is a 400 with the
reason — never a silent fallback, never a non-free font bundled.

Caveats, recorded honestly:

- Montserrat is a variable font; in libass it renders thin (weight
  100). Archivo Black is used for the Hormozi templates instead.
  The picker shows the family; the burn uses the Regular file.
- A font added while the frontend dev server is running is served
  from `public/fonts/` on the next request; no rebuild needed.

## 3. How gradients render

libass has **no gradient fill**, so gradient styles do not go through
ASS at all. When the override has a gradient enabled, `burn_in`
(`backend/captions/burn.py`) switches to the PNG-overlay path
(`backend/captions/gradient.py`):

1. Each caption group is rendered with Pillow as a transparent PNG
   at the video's own resolution.
2. The fill gradient spans the **whole caption block** (all lines of
   the group share one gradient), in the chosen direction.
3. The stroke gradient applies to the outline ring only (the glyph
   silhouette minus the faces).
4. The keyword word is always the solid highlight colour — it never
   takes the gradient.
5. FFmpeg composites each PNG with
   `overlay=enable='between(t,start,end)'`, one input per group,
   then the watermark and audio as usual.

Word grouping and keyword selection are identical to the ASS path, so
the highlight word matches. The editor preview
(`POST /captions/styles/preview`) uses the same Pillow renderer, so
what the preview shows is what the render burns — exact for
gradients, near-exact for solid styles (the real ASS burn differs
only in the per-word pop animation, which a still frame cannot show).

### Limitations (exact, not silent)

- **Gradient captions are static per group.** No per-word pop/scale
  and no karaoke sweep in gradient mode — the whole group appears
  and disappears together. Solid styles keep the template's pop /
  karaoke behaviour.
- **Highlight needs a keyword template.** The highlight colour only
  shows on templates whose caption style highlights a keyword
  (`bold_pop`, `karaoke_fill`, `hormozi_observed` — What-If,
  Faceless Short, Motivation, Storyteller).
  Science Documentary and Finance Authority use `clean_lower`
  (accent mode `none`): there is no keyword word by default, so a
  highlight override on those two is stored but has no visible
  effect. The editor shows the highlight picker for every template;
  the preview shows the truth (no green word appears).
- **Finance two-system burn, ASS path only.** Finance Authority
  burns number groups as headline cards (`finance_headline`) and the
  rest on the caption track. In the ASS path the override applies to
  the caption track only — the headline cards keep the template
  style. In the gradient path the override applies to both tracks.
  (If the headline cards ever need the override too, apply it in
  `burn.py`'s `group_template` closure — one line, untested as of
  2026-11-30.)
- **No `.ass` sidecar in gradient mode.** The style record and the
  highlight decisions go to `<output>.caption_style.json`
  (`render_path: "gradient_png_overlay"`, `gradient: true`,
  `groups`, `highlights`). The `.srt` sidecar is still written.

Every burn — ASS or gradient — writes `<output>.caption_style.json`
with the template, the effective font/size/colours, the gradient
flag, the override as given, and the highlight decisions, so any
render can be audited after the fact.

## 4. Where the editor lives

- `frontend/web/src/components/CaptionStyleEditor.tsx` — the editor
  (font picker with live typeface preview, size slider, fill/stroke
  pickers, gradient toggles + colours + direction, highlight picker,
  reset-to-AI-default, live preview PNG debounced from the preview
  endpoint, add-a-Google-Font input).
- `frontend/web/src/components/CaptionStylesPanel.tsx` — template
  selector + load/save/reset, shared by both embed points. PATCH
  replaces the whole `caption_styles` dict, so saves merge with the
  stored dict; reset deletes that template's key. Includes an
  "All templates — shared default" option (edits the `default` key).
- `frontend/web/src/components/CaptionStylesSection.tsx` — Templates
  tab wrapper with the influencer picker; no influencer selected =
  preview-only mode with an explanatory note.
- Templates page → **Caption styles** tab (4th tab, next to
  Video/Carousel/Quote). `SectionTabs` uses `keepMounted`, so draft
  edits survive tab switches.
- Influencer detail page → Settings → **Caption styles** sub-tab
  (same panel, same component).
- The create-influencer wizard has **no** caption step: it has no
  influencer id until creation, so styles can't be PATCH-saved
  there; they are editable after creation on the detail page.

## 5. Proof

`caption-styles-proof/` — built by `build_proof.py`. All renders are
real FFmpeg burns; every file ffprobe-verified (see `manifest.json`).

- `default.mp4` — Phase 1 fixture (`phase1-proof/speech-input.mp4`,
  real Whisper transcript, 12 words, 3.97s), `hormozi_observed`, no
  override. 640×360, 4.0s, `render_path: ass`.
- `custom-stroke.mp4` — same fixture, fill `#FFE500`, stroke
  `#FF4D2E`, width 8. Frame `custom-stroke-t0.8.png`: red-orange
  outline on every word vs the default's black outline.
- `gradient.mp4` — same fixture, fill gradient `#FFD93D → #FF4D2E`
  vertical, highlight `#31E981`. `render_path: gradient_png_overlay`,
  no `.ass` file. Frame `gradient-t0.8.png` shows the gradient at
  small size.
- `gradient-closeup.mp4` — 1080×1920 generated background, hand-made
  `"$40,000"` transcript (the burn path is identical; the transcript
  is not Whisper — labelled here so the close-up is not mistaken for
  one). Frames `gradient-closeup-t1.3.png` ("What if the Moon":
  yellow→orange→red gradient in the glyphs, "Moon" solid green) and
  `gradient-closeup-t2.9.png` ("$40,000" alone, solid green — the
  money figure is the keyword, exactly as the rules say).
- `highlight.mp4` — same fixture, highlight `#31E981`. Frame
  `highlight-t2.5.png`: the keyword "never" is green; in
  `default-t2.5.png` the same word is the template yellow `#FFEB00`.
- `bebas.mp4` — same fixture, font Bebas Neue, size ×1.5. Frame
  `bebas-t0.8.png`: condensed Bebas caps, visibly larger than the
  default's Archivo Black at the same timestamp.
- `preview-default.png` / `preview-gradient.png` — the editor preview
  endpoint output for the sample text (1080×1920 PNGs).

Tests: `backend/tests/test_caption_styles.py` — 32 tests (override
validation + resolution, font registry + mocked add-font, gradient
pixel assertions, both burn paths on the real fixture, API round-trip
+ reset). Full suite: **643 tests OK (8 skipped)**, run
2026-11-30 ~21:30 EST. `npx tsc --noEmit` clean; eslint clean on all
touched frontend files.
