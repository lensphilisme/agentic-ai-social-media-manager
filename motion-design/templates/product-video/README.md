# product-video — reusable video template

A standalone template for **cinematic product videos from real
screenshots** (Shotcraft grammar): reproduce a real product page from
real screenshots, pick shots from the recipe system, sync cuts to the
music beat, design sound, deliver a polished promo. Proven by the
example: Domino Table Club lobby promo (16s, 4 shots,
`script_example.py`).

## The 4 rules (the whole style in one paragraph)

1. **Reproduce with real screenshots, never redraw.** A real page is
   reproduced ONLY with real screenshots: full-page 2x texture +
   element cutouts + `layout.json` coordinates. Hand-built UI is
   allowed ONLY for scenes that are not reproductions of a real page,
   and ONLY if the build reaches publication quality — a mediocre
   hand-built mockup is worse than no scene at all.
2. **The visual language grows from the product.** Extract the
   product's own design system into a design spec first: fonts, sizes,
   grid, colors. Every title, subtitle, number and effect reuses those
   tokens. The video looks like the product because it IS built from
   the product's own design language — never from a generic template.
3. **Cinematic feel comes from camera, light, rhythm, sound.** Not
   from flashy animation. The core moves: single-hero complete action
   arc (spotlight → push in → float → return); physics-driven
   acceleration (never linear, never floaty); side-angle orbit
   close-ups for the money detail; riser → impact → sparkle sound
   phrases matched to the visual arc.
4. **One shot = one effect, then HOLD.** One shot carries exactly one
   effect. After the key information lands, HOLD: brand lockup ≥1s,
   batch-animation tail 0.5s still, opening hero action a full 3s.
   Never repeat a technique or a tagline in one video — a second use
   reads as a mistake, not a motif. (The engine enforces this: a
   technique used twice raises.)

## The iron rule: screenshots are footage, not decoration

The full-page texture and the cutouts in `assets/` are the footage.
Every new video re-captures the product's real pages — same rules,
fresh pixels. Reusing the example's Domino screenshots for a different
product is a failure, even if the grammar is correct.

## Making a new video (5 steps)

1. **Capture:** local dev server (or the live URL) + headless browser
   — full-page screenshots at 2x, element cutouts, and a `layout.json`
   with every element's coordinates. Record the capture date + URL.
2. **Design spec:** extract fonts, sizes, grid, colors into the spec
   (`Film.write_spec`); every title/effect reuses those tokens.
3. **Map moments to shots:** opening hero → opening shot, feature
   callout → camera/ui-entrance shot, numbers → data shot, close →
   outro shot. One hero per shot, one effect per shot, one technique
   used once.
4. **Copy `script_example.py`** → `script_myvideo.py`; set the shot
   map, headlines (the product's own words — never invented copy),
   timing. Keep the holds: lockup ≥1s, hero action ≥3s.
5. **Render:** `export TMPDIR=~/workspace/motion-reels/.tmp`, then from
   `example_build/`: `npx hyperframes render -f 30 --format mp4 -c
   index.html -o out.mp4`. Beat-sync + sound (below), then final
   review by a clean-context reviewer before delivery.

## Beat sync (for strong-BGM films)

Beat analysis FIRST: fit the true BPM and phase plus kick/snare/hi-hat
detection. The timeline is written in beat numbers, not seconds. Cut
error ≤3 frames on re-measurement — re-measure after the edit, don't
trust the first pass. Deliver TWO versions: with BGM, and without BGM
but keeping the SFX.

## Sound design

SFX from Freesound: CC0 by default, verify the license per item, and
auto-generate attribution + hash + audio measurements for every sound
used. Keep BGM alternatives in an assets folder so the track can be
swapped without rebuilding the edit.

## Engine (`template.py`)

`Film(title, duration, spec)` — `spec` defaults to the measured Domino
spec below; pass a new product's spec for a new product:

| Method | What it does |
|---|---|
| `hero(sid, img, t0, t1, title, sub)` | Spotlight → push in → float → return, full 3s+ arc |
| `closeup(sid, img, t0, t1, title)` | Side-angle orbit pan across a cutout at 1.35× |
| `feature(sid, img, headline, t0, t1, sub)` | Cutout settles, headline lands in product type, HOLD |
| `lockup(sid, brand, tagline, t0, t1)` | Outro brand lockup, held ≥1s, nothing else moves |
| `write_spec(path)` | Writes the extracted design spec for the next video |

- **Deterministic:** no `Date.now()`, no `Math.random()` — seeded
  values only; the same inputs always render the same frames.
- **Seek-safe:** plain GSAP transform tweens on wrapper divs; hidden
  states baked as attributes; no `onUpdate`, no `tl.call`.

## Design spec (measured, don't guess)

From `assets/hero-viewport.png` (Domino lobby, 2026-12-03):

| Token | Value | Where |
|---|---|---|
| felt | `#0D2117` | page background (dark green felt) |
| card | `#0A1B14` | card background |
| brass | `#EDBF3F` | CTA gold ("Jwe solo kounye a") |
| gold | `#F4D375` | headline gold ("MOUN VRE.") |
| cream | `#F4F0E5` | headline cream / body text |

Type in the example is Poppins Bold (the shared font) standing in for
the product's chunky display face — the closest available OFL match;
the spec records the product's own sizes/weights, not the font file.

## What transfers from the skill — and what does not

The skill (`motion-design/skills/product-video/SKILL.md`) renders in
**Remotion + Node**, which is NOT installed on this VM. The techniques
transfer to HyperFrames/GSAP: the recipe-card system, the
real-screenshot rule, the design-spec discipline, the beat-sync
method, the hold discipline, the sound sourcing. The engine here is
HyperFrames; the shot grammar is Shotcraft's. Say plainly that
Remotion is not the engine here.

## What is missing (honest gaps)

- **The 124-card recipe library is not vendored here.** The skill's
  core is 124 shot recipe cards in 11 categories (camera, data,
  effects, interaction, opening, outro, rhythm, transition,
  typography, ui-entrance + attribution), each with motion core,
  parameter table, pitfalls, and a reference implementation. This
  template implements the grammar (4 shot builders + the 4 rules) and
  the shot-mapping discipline — but a card name must be validated
  against the library index before use, and the library is not in
  this repo, so no card name is claimed here. Fetch the upstream
  Shotcraft library before promising a card by name.
- **No BGM track in the example.** The example is silent: beat sync
  needs a real BGM track (BPM/phase fit first), and none is bundled.
  The shot timings are written in seconds; a scored version rewrites
  them in beat numbers.
- **No SFX in the example.** The riser → impact → sparkle phrases
  need real CC0 recordings + attribution; none are bundled.
- **Room-code caution — REDACTED, do not undo.** The live lobby shows
  the user's permanent room code in the "Kòd sal la" field. The hero
  shot frames that field legibly, so the code digits were painted out
  of `assets/full-page.png` and `assets/hero-viewport.png` (flat
  field-background patch over the digits only; the "#" prefix glyph
  remains). The assets are real screenshots with this one privacy
  redaction — re-capture before re-using, and never feature a live
  private code. Do not restore the digits from the capture.

## Files

- `template.py` — the engine (Film: hero, closeup, feature, lockup)
- `script_example.py` — complete declarative example (Domino lobby, 16s)
- `assets/` — REAL screenshots: `full-page.png` (2x, 2160×3840),
  element cutouts (`cut-hero-title`, `cut-cta-solo`,
  `cut-join-title`, `cut-create-title`), `layout.json`
  (capture 2026-12-03, https://domino-team.vercel.app/)
- `example_build/` — generated `index.html` + assets
- `../../_shared/` — gsap.min.js + Poppins Regular/Bold (OFL)
