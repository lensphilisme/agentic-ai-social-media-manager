# Caprasimo verification — narrator caption typeface (2026-10-31)

The restudy (analysis_B) identified the AI-narration reels' caption as a
heavy rounded serif in the Cooper Black lineage — NOT a slab serif — with
Caprasimo (Google Fonts, OFL) as the closest free match. Before committing
it to the template, Caprasimo was verified by render-comparison:

**Method.** Three caption lines were rendered in Caprasimo at matched
cap-height (~44px, calibrated per-font via PIL `getbbox("N")`) in the
template's narrator colors (white `#FDFFFE` + gold `#EDE021`) with the
specified soft drop shadow (3px offset, 4px blur, 45% black), and stacked
against 2x crops of the real reels' caption bands (rows 850–1070):

1. `restudy/7459865506049232133/f0001.jpg` — "Never go to sleep" ("Never" gold)
2. `restudy/7297610427280805126/f0003.jpg` — "a guy in Iowa," ("Iowa," gold)
3. `restudy/7380413927735250182/f0001.jpg` — "If you're seeing" ("seeing" gold)

A second candidate, **Crete Round** (Google Fonts rounded slab serif), was
rendered the same way as the alternate.

**Result: Caprasimo CONFIRMED.** It matches the Cooper-Black lineage on
every diagnostic glyph across all 3 frames:
- single-story `a` with ball terminal (rules out Bitter-style closed bowls)
- `g` with the curled ear
- curled `y` descender
- low stroke contrast, rounded terminals throughout
- heavy display weight matching the on-screen voice

Crete Round FAILS (too light, wrong skeleton — reads as a different
typeface family entirely). Comparison sheets: `/tmp/capcmp_*.png`.

**Known delta (documented, not fixed):** the production face is ~7%
narrower than Caprasimo at equal cap-height (measured "Never go to sleep":
471px on-screen vs Caprasimo-60px at 508px) — likely the commercial Cooper
Black or a condensed Cooper cut. The template keeps 62px per the
cap-height measurement (42–48px, in range) and holds narrator lines to
600px; the ~7% width difference is the accepted cost of a free match.

**Files:** `assets/Caprasimo-Regular.ttf` (OFL, from
github.com/google/fonts `ofl/caprasimo/`).
