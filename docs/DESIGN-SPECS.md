# Design Specs — Viral Social Post Templates

> **Purpose:** measured design specifications for the template bank (the workstream
> that expands the current 6 templates to 20+). Every number below comes from a
> public source listed in §12, or is explicitly flagged as a convention /
> unverified. Research date: **2026-11-29**.
>
> **Current state (for reference):** 6 Pillow templates in
> `backend/media_engine/providers/phase2_templates.py` — `quote` (1080×1080),
> `x_post` (1200×675), `bold_type`, `minimal`, `news_headline`, `story_9_16`
> (1080×1920) — plus Satori templates on the frontend. This document tells the
> template-bank workstream what to build next and what measurements to hold.

---

## 1. Canvas sizes — verified

| Canvas | Size (px) | Ratio | Status |
|---|---|---|---|
| X / Twitter in-feed image | **1200 × 675** | 16:9 | ✅ Confirmed. X publishes **no official organic size**; 1200×675 is the universal working convention (Sked Social, MediaSizes, Postiz, Screensnap, Design.com.ua — all checked Oct–Nov 2026 against X Help Center / dev docs). **1600 × 900** (same 16:9) is the sharper alternative for retina timelines; same layout, higher-res export. |
| X square / portrait variants | 1200 × 1200 (1:1) · 1080 × 1350 (4:5) | 1:1 / 4:5 | ✅ Confirmed as valid single-image options. Square is best for quote cards; portrait takes the most mobile feed space. |
| X link card (`summary_large_image`) | **1200 × 628** | ~1.91:1 | ✅ Confirmed (min 300×157, max 4096×4096, < 5 MB). Note: 2 px shorter than the FB/OG 630 — the same 1200×630 file renders fine. |
| Instagram square feed | **1080 × 1080** | 1:1 | ✅ Confirmed (Buffer, Iconosquare, Sked Social, PerfectCorp, CreateThat — all Nov 2026). |
| Instagram portrait feed | **1080 × 1350** | 4:5 | ✅ Confirmed. The recommended default for scheduled/API posts; Meta's publishing API accepts 4:5 → 1.91:1. |
| Instagram tall feed (in-app only) | 1080 × 1440 | 3:4 | ⚠️ Confirmed but **API-limited**: Instagram keeps 3:4 uncropped when posted from the app (since May 2025), but Meta's publishing API does **not** accept it. Do not make 3:4 the default for scheduled posts. |
| Instagram landscape feed | 1080 × 566 | 1.91:1 | ✅ Confirmed. Widest feed ratio; looks small in feed, grid shows only the middle. |
| Instagram / Facebook story | **1080 × 1920** | 9:16 | ✅ Confirmed (all sources). Story ads may use 1440 × 2560 (same 9:16). |
| Facebook link / landscape | **1200 × 630** | 1.91:1 | ✅ Confirmed. Meta's recommendation for link shares ("at least 1200 × 630, as close to 1.91:1 as possible", max 8 MB; 600×315 minimum for the large card, 200×200 floor). Same size is the universal Open Graph `og:image`. |
| Facebook feed photo (square / portrait) | 1080 × 1080 · 1080 × 1350 | 1:1 / 4:5 | ✅ Confirmed (Buffer, Influencer Marketing Hub, Dash Social). **Correction to the brief:** 1200×630 is the *link/landscape* size, not the only FB feed size — native FB photo posts are usually square or 4:5 portrait, and portrait "tends to outperform square" (Buffer). Build FB quote cards at 1080×1080 or 1080×1350, and reserve 1200×630 for link previews / horizontal graphics. |
| Facebook story | 1080 × 1920 | 9:16 | ✅ Confirmed. Same canvas and safe zones as IG stories. |
| Instagram carousel slide | 1080 × 1350 (4:5) or 1080 × 1080 (1:1) | 4:5 / 1:1 | ✅ Confirmed. All slides must share one shape; size follows the first slide. Up to **20 slides** per carousel (Instagram, 2026). |
| Profile pictures (reference only) | IG/FB 320 × 320 · X 400 × 400 | 1:1, shown as a circle | ✅ Confirmed. Corners are always cropped — keep faces/logos centred. |

**File limits to enforce in the renderer:** X images ≤ 5 MB each (GIF ≤ 15 MB web);
FB/OG ≤ 8 MB (aim ≤ 300 KB for WhatsApp-friendly OG); IG feed JPG ≤ 8 MB via API.
Export PNG for text-heavy cards (crisper type), JPG q80–85 for photo backgrounds.

---

## 2. Safe padding / safe zones per canvas

General rule, confirmed across sources: **never put essential text in the outer
5% of any feed canvas** — feeds and the profile grid trim edges inconsistently,
and since Jan 2025 the IG profile grid shows 3:4 tiles, so a 4:5 post loses a
thin strip on each side and a square post loses more.

| Canvas | Minimum edge padding | Safe text area | Notes |
|---|---|---|---|
| IG square 1080×1080 | **60 px all sides** (≈5.5%) | 960 × 960 centred | Noondesk: "at least 60 px on a 1080 px post". TypographyMaster: 5% minimum. Grid crop: keep the *key* element inside the central 3:4 window (810 px wide). |
| IG portrait 1080×1350 | **60 px sides, 60–90 px top/bottom** | 960 × ~1200 | Same 60 px side rule; extra top/bottom margin protects against feed-preview cropping. Grid shows a 1013×1350 centre crop — keep the headline inside it. |
| X 1200×675 | **48–60 px all sides** (≈4–5%) | ~1080 × ~555 | Scale the 1080-canvas 60 px rule by width (1200/1080 ≈ 1.11 → ~67 px); 48 px is the practical floor. Timeline crops multi-image grids, not single images. |
| X 1600×900 | **80 px all sides** (60 px × 1.48) | ~1440 × ~740 | Same rule scaled. Prefer designing at 1200×675 and exporting at 1600×900 rather than laying out twice. |
| FB 1200×630 (OG/link) | **100 px sides, 65 px top/bottom** | 1000 × 500 centred | OpenGraphImage: keep text/logos inside the inner **1000×500** safe zone (83% × 79% of canvas) — link previews crop edges on some surfaces. |
| FB square/portrait | Same as IG square/portrait | — | Same 60 px rule. |
| Story 1080×1920 | See §8 | **1080 × 1420** (organic) / **960 × 1320** (text) | Top 250 px + bottom 250 px (organic) or 250 top / 340 bottom (strict, §8). |

**Scaling rule for the template bank:** design every layout at its native canvas,
but express padding and type as **fractions of canvas width** (e.g. padding =
5.5% of width) so one layout spec ports across 1080 / 1200 / 1600 widths.
Font sizes in §3 are given at each canvas width for this reason.

---

## 3. Font sizes (px at each canvas size)

Sources disagree on absolute numbers — the disagreement is real and recorded
here rather than averaged away. Two schools:

- **"Minimum legible" school** (Lumina, Coversin, Noondesk): headline ≥ 28–32 px,
  body ≥ 18–22 px at 1080 width. These are floors, not targets.
- **"Comfortable on a phone" school** (TypographyMaster, aiCarousels, TypeSmith):
  a phone shows a 1080 px slide at ~360 pt wide (⅓ scale), so 1080-canvas px ÷ 3
  ≈ on-screen points. Apple's minimum is 11 pt (≈33 px on canvas) and default
  reading size is 17 pt (≈51 px on canvas). Headlines 48–96 px, body 33–51 px.

**Recommendation: build to the "comfortable" column; treat the "minimum" column
as a hard floor the linter must never go below.**

### 3a. 1080-wide canvases (IG square 1080×1080, IG portrait 1080×1350, FB square/portrait)

| Role | Comfortable range | Ideal | Hard floor | Weight / notes |
|---|---|---|---|---|
| Display headline | 48–96 px | **64 px** | 48 px | Black/ExtraBold (800–900). Must parse in < 2 s. Max ~8 words. |
| Quote text (hero) | **70–90 px** | 80 px | 70 px | The quote is the largest element in the image — larger than logo, brand, decoration. Max 4 lines, ≤ 20 words (Coversin). |
| Subhead / support line | 32–44 px | 36 px | 32 px | SemiBold/Bold for subheads (24–40 px range per TypographyMaster); Noondesk example: 36–44 px regular on 1080×1350. |
| Body copy | 33–51 px | **40 px** | 33 px | Regular/Medium. 51 px = Apple 17 pt comfortable reading. Feeds: max 4–5 lines of body. |
| Attribution / author | 32–40 px | 36 px | 32 px | Bold, after a dash or under the quote, separated by a short rule. |
| Small print / CTA / handle | 26–30 px | 28 px | **24 px** | Regular/Medium. Below 24 px "is hard to read" on a 1080 graphic (Noondesk); aiCarousels flags < 24 px as unreadable on a phone. Page numbers / source lines may sit at 24 px, never below. |
| Decorative opening quote mark `“` | 120–200 px | ~150 px | — | Display face, accent colour; sits above the quote text, not inline. |
| Big number / stat (§10) | 120–200 px | ~160 px | 96 px | Condensed Black or heavy grotesque; number is the hero. |

### 3b. 1200-wide canvases (X 1200×675, FB 1200×630)

Scale 1080 sizes by **1.11×** (1200/1080):

| Role | Range at 1200 wide | Notes |
|---|---|---|
| Display headline | 53–107 px (ideal ~71 px) | |
| Quote text | 78–100 px | |
| Subhead | 36–49 px | |
| Body copy | 37–57 px (ideal ~44 px) | |
| Attribution | 36–44 px | |
| Small print / CTA / handle | 29–33 px (floor 27 px) | |
| X-card body text (inside the fake tweet) | **17–22 px at rendered size is wrong for a card** — see §9: the X-card pattern reproduces X's own 15–17 pt UI text scaled to the card; at 1200×675 canvas that is **28–36 px** for body, **30–34 px** bold for the display name, **26–28 px** for @handle/time. Do not use feed-headline sizes inside a screenshot card — it stops looking like a screenshot. |

### 3c. 1600-wide canvas (X 1600×900, sharper export)

Scale 1080 sizes by **1.48×**: headline 71–142 px (ideal ~95 px), quote
104–133 px, body 49–76 px, small print floor 36 px. In practice: lay out at
1200×675 and render at 1600×900 with the same relative sizes.

### 3d. Story 1080×1920

| Role | Range | Notes |
|---|---|---|
| Headline | 60–96 px (ideal ~72 px) | Story text should be 36–60 px minimum per TypeSmith; 72 px reads at a glance. |
| Body / support | 40–54 px | Headline-only is the norm: 1–2 lines max (Lumina). |
| CTA / handle | 30–36 px | Must sit inside the safe zone (§8), never in the bottom 340 px. |

### 3e. Type rules that hold at every size

- **Max 2 typefaces per image** (one display, one body) — unanimous across sources.
- **Weight carries hierarchy first, size second.** Thin/light weights (100–300) disappear under feed compression — never use them for text that must be read.
- **Line height:** ~1.1 for headlines, ~1.3–1.5 for body (WCAG 1.4.12 also requires layouts to survive 1.5 line height).
- **Never set main text in a script/decorative face** for more than a few words; avoid italics, underlines and outlines on social graphics (Noondesk).
- **Use curly quotes/apostrophes** (“ ” ’), not straight ones, on quote cards.
- **Break lines at natural pauses; never strand one word alone on the last line.**
- **Left-align longer quotes; centre short ones (1–2 lines).**
- **Preview check:** zoom the canvas to ~33% (≈ phone feed width, ~360 px) — if you have to squint, the type is too small. The template-bank linter should automate this: render at 360 px wide and flag any text block whose x-height is < ~4 px on screen.

---

## 4. Line length (characters per line)

The classic print range **45–75 characters per line (cpl), ideal 66**
(Bringhurst, via Wikipedia / UXPin / Typeyeah) holds up on screens — but
**social graphics are not body copy**, and the phone imposes its own limit:

| Context | Target | Notes |
|---|---|---|
| Sustained body copy (captions, long text) | **45–75 cpl, ideal 66** | Below 45 the eye jumps too often; above ~80 the eye loses the line on the return sweep. Novice readers: 34–60 (ideal ~45); experienced: 45–80 (ideal ~60–66). |
| Body text inside a 1080 px image | **30–45 cpl** | A phone shows the image at ~360 pt wide; at comfortable body size (40–51 px on canvas) only ~35–45 characters fit. This is a physical constraint, not a choice — design the column width to land here. |
| Headline | **≤ 8 words, 1–2 lines** | "More than 8 words in a headline — feed scanning doesn't allow it" (TypographyMaster). |
| Quote card | **≤ 20 words, max 4 lines** | Longer → split into a carousel, one part per slide (Coversin, Picbolt: 3–5 lines at large size). |
| Carousel body slide | **1–2 sentences, ≤ ~140 characters** | One idea per slide; if it needs a paragraph, split it (§7). |
| X-card body (fake tweet) | **≤ 280 characters total** (real X limit) | In practice viral screenshot cards are 1–3 short lines; keep under ~200 characters so the card stays compact at 1200×675. |
| Story text | **1–2 lines, ≤ ~60 characters total** | Headline-only format (§8). |

**Implementation:** the renderer should measure real text with the real font
(Pillow `textlength` / Satori layout) and **auto-shrink or split** when a block
exceeds its cpl budget — never silently overflow the safe area. Prefer
shortening the copy (or splitting a slide) over shrinking below the §3 floors.

---

## 5. Contrast rules

**Standard: WCAG 2.2 Success Criterion 1.4.3 (Level AA)** — verified against
W3C and WebAIM:

| Text type | Minimum ratio (AA) | Enhanced (AAA) |
|---|---|---|
| Normal text | **4.5:1** | 7:1 |
| Large text | **3:1** | 4.5:1 |
| Non-text (icons, meaningful graphics, UI components — SC 1.4.11) | **3:1** vs adjacent colours | — |

**What counts as "large text" on our canvases:** WCAG defines large as
≥ 18 pt (≈24 CSS px) or ≥ 14 pt bold (≈18.7 CSS px). On a 1080-wide canvas
shown at ⅓ scale on a phone, that maps to **≥ 72 px regular, or ≥ 56 px bold**
(aiCarousels). So in practice:

- **Headlines and quote text (≥ 72 px, or ≥ 56 px bold) may use 3:1.**
- **Everything smaller — body, attribution, handles, CTAs, watermarks that
  carry information — needs 4.5:1.** (Watermarks/logos are exempt as logotypes,
  but a handle that is meant to be read should still pass 4.5:1.)
- **Target 7:1 for body text** wherever the palette allows; 4.5:1 is a floor,
  not an aesthetic goal — "users with mild colour-vision deficiency,
  age-related vision loss, or low-quality displays prefer 7:1 or higher"
  (DisabilityWorld summary of WCAG).

**Practical rules for the template bank:**

1. **Compute, don't eyeball.** Ratio = (L1 + 0.05) / (L2 + 0.05) from relative
   luminance. The renderer/linter must compute the ratio for every text/background
   pair at render time and reject (or auto-fix) pairs below the thresholds above.
2. **Never put text directly over a busy photo.** Darken, blur, or add a scrim
   (solid or gradient overlay, typically 40–70% black) first, then measure
   contrast against the *darkened* background.
3. **Colour is never the only signal** (WCAG 1.4.1): a highlighted keyword must
   differ by weight, underline, or background — not hue alone.
4. **Accent colours are for large text and decoration.** A brand accent that
   passes 3:1 at headline size usually fails 4.5:1 at body size — keep accents
   out of small text unless verified.
5. **Thin weights need more contrast, not less:** a 300-weight face at 4.5:1 is
   still hard to read on a phone. Prefer weight ≥ 600 for anything under 40 px.
6. **Test on a real phone screen, outdoors if possible.** Compression + glare
   cost roughly one contrast step in practice.

**Safe starter pairs (all ≥ 7:1, verify in code anyway):** white `#FFFFFF` on
near-black `#0F1419` (15.9:1); black `#0F1419` on off-white `#F7F4EC`
(~15:1); white on `#1A1A2E`; `#111111` on `#FFD60A` (yellow, ~12:1).
**Known risky pairs:** white on brand yellow/orange, grey `#536471` on white
(4.8:1 — passes AA for normal text but only just; X uses it for *secondary*
text at small sizes — do not use it for body copy in our cards), any mid-grey
on mid-colour.

---

## 6. Handles, attribution & watermarks — placement per format

### 6a. Attribution (who said it)

| Format | Placement | Size | Style |
|---|---|---|---|
| Quote card | **Below the quote**, after a short horizontal rule (or an em-dash prefix: "— Name") | 32–40 px at 1080 wide (§3a) | Bold name; source (book/speech) one step smaller, muted, 26–30 px. Never larger than the quote. |
| X screenshot card | **Top row** with avatar: bold display name + @handle + verified check + time (§9) | Name 30–34 px, handle/time 26–28 px at 1200 wide | Handle/time in secondary grey `#536471` (light) / `#71767B` (dark). |
| Carousel body slide | **Bottom-left or bottom-centre**, same spot every slide | 24–28 px | Small, consistent; never moves between slides. |
| Story | **Bottom of the safe zone** (above the 340 px bottom reserve) or top-centre under the profile bar | 30–36 px | Keep inside §8 safe area. |
| News headline card | **Byline under the headline**, or a "source" line at the bottom | 26–30 px | Muted; include outlet/date when the claim needs it. |

**Attribution integrity rule (from Coversin):** a quotation mark is a promise
someone said those words. If the source cannot be verified against at least two
reputable sources, drop the name — publish as an unattributed line or a brand
original. Never invent attribution. The template bank must not auto-attach a
famous name to a generated line.

### 6b. Watermark / handle lockup (brand credit that survives reposts)

Consensus across GridPeek, Toolz, FreeWatermarkCreator, ProImageKit:

| Setting | Spec |
|---|---|
| **Default position** | **Bottom-right corner** — conventional, least intrusive. Bottom-centre is the alternative for quotes/infographics (credit is easier to read) and for stories (see below). |
| **Size** | **3–5% of image width** for a text handle (≈32–54 px tall at 1080 wide); logo mark **120–180 px wide** at 1080×1080. Never so small it vanishes at thumbnail size — test by shrinking the image to ~130 px wide (one profile-grid tile on a phone) and checking legibility. |
| **Opacity** | **40–60%** for the standard mark (visible but not dominant); 50–80% when attribution is the priority; 15–30% only for a faint aesthetic mark (weak attribution). |
| **Margin from edge** | **2–3% of image width** (≈22–32 px at 1080) — *inside* the §2 safe padding, but **not** in the outer 5% strip that the grid crops (a mark at the absolute edge gets clipped). |
| **Colour** | White with a subtle drop shadow, or black on light backgrounds — shadow makes one mark work on both. |
| **Story placement** | **Bottom-centre, 10–15% up from the bottom edge** (≈190–290 px up on 1080×1920) — the reply bar covers the absolute bottom. Never bottom-right on stories (reaction/share buttons sit there). |
| **Avoid** | Dead centre (distracting, and the one place a crop can't remove — only for proofs you're selling); over faces or the main subject; the outer 5% left/right (grid crop since Jan 2025). |
| **Tiled watermark** | Only for high-value/preview images: 10–25% opacity, repeated across the frame. Too intrusive for viral feed content — do not use as a default. |

**Per-format watermark map (template-bank default):**

- Feed square/portrait (IG/FB): bottom-right, 40–60% opacity, 2–3% margin.
- X card (1200×675): bottom-right *inside* the card, or omit — the @handle in the
  top row already attributes it; a second mark looks fake. Prefer a small
  bottom-right `@handle` at 24–27 px, 50% opacity.
- Carousel: same corner on **every** slide (consistency = brand recognition);
  cover slide may use bottom-centre for visibility in the grid.
- Story: bottom-centre, above the reply bar (§8).
- Quote card: bottom-centre `@handle` under the attribution is the viral norm
  for quote/infographic reposts (FreeWatermarkCreator).

---

## 7. Carousel anatomy

Instagram allows up to **20 slides**; effective carousels use **6–10**
(HSM University). Facebook carousels: 2–10 images at 1200×1200 (1:1).

### Slide roles

| Slide | Job | Content spec |
|---|---|---|
| **1 — Cover** | The hook. The only slide most people see; it decides the swipe. | One short headline, large type (headline sizes §3), specific payoff ("7 budget meals under $5", "How I organise 10,000 photos"). 5–10 words on slide 1 correlates with **+41% engagement** (Later, cited by PanoCollages). Add a number when it's a list — it tells people how long the swipe is. Add a swipe cue (§7b). Must read at grid-thumbnail size. |
| **2 — Context / "you're in the right place"** | Confirm relevance, set expectations | Name the reader ("If you run a small shop…"), state what they'll get, or why the topic matters. Some creators design slide 2 as a *second hook* — platforms may show it to people who scrolled past slide 1. |
| **3…N−2 — Body** | One idea per slide | Short heading + 1–2 sentences (≤ ~140 chars). If a slide needs two headings, split it. Keep heading, body and page number in the **same position on every slide** — the eye must not hunt. Vary text-heavy / image-heavy slides within the system to hold interest. |
| **N−1 — Summary / payoff** | The takeaway, checklist, or result | All steps on one slide. Often the most-saved slide — design it to be screenshotted on its own (it must carry the handle/watermark, §6). |
| **N — End / CTA** | One clear ask | Save, share, follow, or comment — **pick one**. "A closing slide with four asks gets none of them" (Postpane). Include credit/sources here if the carousel used them. |

### 7a. Numbering

- **Sequential content:** number every body slide — "Step 1 of 5", "2/7", or a
  simple counter in a fixed corner (bottom-left is the common spot; keep it
  24–28 px, muted).
- **Non-sequential content** (e.g. independent tips): numbering is optional;
  a progress treatment (dots or a thin progress bar) is enough.
- Numbering must be in the same place on every slide, in the same style.

### 7b. Swipe cues (so people know there is more)

Use **at least one** on the cover, and a subtler one on body slides:

- Text cue: **"Swipe →" / "Swipe to learn more" / "→"** at the right edge,
  bottom-right, 28–32 px, accent colour. ("Swipe" + arrow beats arrow alone.)
- **Partial-element bleed:** let an image, shape, or line run off the right edge
  so the viewer sees it continue — the eye swipes to complete it. This is the
  highest-craft cue and the one seamless/panorama carousels rely on.
- **Progress dots / bar:** a thin bar or dots at the bottom showing position
  (leave the bottom 60 px clear of body text so platform dots don't collide).
- **Numbered series on the cover** ("1/7") also signals more slides.

### 7c. Continuity rules

- One background treatment, max 2 fonts, one brand palette across all slides.
- Consistent grid/margins and fixed positions for heading, body, number, logo.
- A visual thread (line, shape, colour block) that runs across slide boundaries
  encourages swiping; a seamless panorama (one wide image sliced across slides)
  is the extreme version — see §10, pattern 6.
- End some body slides with a bridge line ("But the order matters — here's why")
  to pull the reader forward.
- Caption: hook in the first line — IG shows ~the first **125 characters**
  before "…more". Caption limit 2,200 characters; hashtag limit now **5**
  (Instagram cut it from 30 in Dec 2025, per Postpane — verify before relying on
  it for scheduling copy).

---

## 8. Story text placement (1080×1920)

Three figures circulate and they answer different questions — record all three,
design to the strictest:

| Figure | Top reserve | Bottom reserve | Resulting safe block | Source |
|---|---|---|---|---|
| Measured UI chrome (what the app physically covers) | ~250 px | ~250 px | 1080 × 1420 centred | Community measurement; Buffer, AspectFit, Design.com.ua |
| Meta's stated text/logo guidance (Sprout Social / Hootsuite, via Argil) | 250 px | **340 px** | **1080 × 1330 centred** | Published guidance; the extra bottom reserve is the reply bar |
| Meta Ads Guide (story ads) | 14% = **269 px** | 35% = **672 px** | 1080 × ~979, sides 6% = 65 px | Meta Ads Guide — applies to ads, not organic, but is the strictest bound |

**Template-bank rule: keep all essential text, faces, logos and CTAs inside the
central 1080 × 1330 block (250 px top, 340 px bottom). For text overlays specifically,
use the conservative 960 × 1320 block (60 px sides, 300 px top/bottom).**

| Zone | What sits there | Keep out |
|---|---|---|
| Top 0–250 px | Progress bar, profile bubble + name + time, mute/close buttons | All text, logos, faces, CTAs |
| Top third (≈250–830 px) | **Best zone for the headline** — thumb-friendly, clear of overlays (TypographyMaster: "message sits in the top 60%, biased toward top third") | — |
| Middle (≈830–1230 px) | Safe for body/support line, image, stat | — |
| Bottom 1230–1580 px | Lower safe area; OK for a secondary line | CTAs that must be tapped (too close to the reply bar) |
| Bottom 1580–1920 px (340 px) | Reply/message field, reaction emojis, share button, CTA stickers | All text, logos, CTAs, watermarks at the edge (watermark goes bottom-centre *above* this zone, §6b) |

**Story format rules:**

- Headline-only: **1–2 lines maximum**; a story is a glance, not a read.
- Text should occupy **≤ 30% of the canvas area** in feed terms; on stories the
  equivalent is: one message, lots of air around it.
- If the story is a reshared feed post, the post preview sits centre — keep
  any added text in the top third.
- Facebook Stories use the identical canvas and zones.

---

## 9. X text-post card anatomy (the screenshot-style card)

This is the single most-reposted image format on Instagram/LinkedIn: a fake (or
real, with permission) X post rendered as an image. Measurements from the
`social-x-post-card` skill spec (agskills.dev) and X-post-card tooling
(zytool, imagesv2, x-jumper, rendermcp), cross-checked against X's own palette:

| Element | Spec |
|---|---|
| Canvas | **1200 × 675** (16:9) or **1080 × 1080** (square, for IG feed). Height grows with text on some tools (1200×Auto) — for our renderer, fix the canvas and wrap text; do not grow it. |
| Card | Centred, **16 px corner radius**, 1 px border (`#2F3336` dark / `#EFF3F4` light), soft shadow, **16 px inner padding** (scale ×1.5–2 at 1200 wide → 24–32 px padding). |
| Background | Dark `#0F1419` **or** light `#FFFFFF`. Dark reads as "real X at night" and is the viral default; light is cleaner for carousels. Offer both. |
| Top row | Round avatar **48×48 px** (at 1200 wide: 72–96 px), then **bold display name** (30–34 px), **@handle + · + time** in secondary grey (26–28 px), blue verified check if applicable. X logo (single-line SVG) top-right. |
| Body text | **28–36 px** at 1200 wide, weight 400, line height ~1.35. `#`/`@`/links in X blue **`#1D9BF0`** — tokenise these, do not colour whole sentences. |
| Optional media | One image, 16:9, 12 px radius, below the text. Optional quote-tweet embed: smaller nested card, grey background, 12 px radius. |
| Engagement row | Four icons + counts in a row: **reply / repost / quote / like**, grey, in X's order, with compact counts (**1.2K / 4.5M** formatting — never raw 1234). |
| Views row | Eye icon + compact view count, small grey text, below the engagement row (mobile detail view) or inline at right. |
| Colours | Light: bg `#FFFFFF`, text `#0F1419`, secondary `#536471`, border `#EFF3F4`, accent `#1D9BF0`. Dark: bg `#0F1419` (or `#000000` for true-black X), text `#E7E9EA`, secondary `#71767B`, border `#2F3336`. |
| **Ethics guardrail** | This pattern must only render **the user's own posts, content they are cleared to share, or clearly labelled demos**. Never fabricate a post attributed to a real person — impersonation carries defamation / right-of-publicity risk (stated by imagesv2 and zytool). The template takes `display_name`/`handle` as inputs; default them to the influencer's own identity, never a real third party. |

**Why it works:** it is a native-format pattern interrupt — it doesn't look like
an ad or a designed graphic, so the thumb stops. Keep it visually faithful:
the moment the card looks "designed" (brand gradients, extra logos), it loses
the effect. The only brand element is the @handle itself.

---

## 10. Facebook viral text / quote posts

What the data says (Socialinsider, 22M+ FB posts analysed; socialk.it;
CloudCampaign):

- **Text-only status posts peak under 30 words** (0.23% engagement — the best
  short-form FB rate). Reels/albums/images peak at **30–60 words** (0.28%).
  Long personal captions *can* work, but only as a full story that earns the
  scroll: storytelling posts run **600–1,200 characters**, educational posts
  **300–600 characters**. The feed truncates post text after **~477 characters**
  ("See more"), so the hook must land in the first 3–4 lines.
- **Structure that works:** hook line → line break → short paragraphs of 2–3
  sentences max (single line breaks liberally; walls of text kill engagement
  even when the content is good) → one specific question people can answer fast
  ("Which one should we open next?" beats an open-ended question) → link in the
  first comment, not the body (off-platform links get less reach).
- **For our renderer:** FB quote cards should use the **1080×1080 or
  1080×1350** canvas (§1 correction), not 1200×630 — 1200×630 is for link
  previews. FB caption copy that accompanies the image should follow the
  lengths above; the *image itself* carries the quote, the *caption* carries
  the story and the question.
- **Hashtags:** 0–2 on Facebook; they matter far less than on Instagram.
- **Avoid ALL CAPS** for whole words/phrases; one capitalised word for emphasis
  is fine. Avoid explicit engagement bait ("comment YES if…") — Facebook
  penalises it.

---

## 11. Design patterns worth turning into templates

Six patterns, each distinct enough to be its own template (or template family).
Patterns 1–3 are the three the brief explicitly asked for; 4–6 are the
highest-value additions from the research.

### Pattern 1 — Gradient accent bar

- **Look:** a solid or near-solid background (off-white, near-black, or brand
  colour) with a **single bold gradient bar** — vertical bar on the left edge
  (16–32 px wide, full height) or a horizontal bar under the headline
  (full text width, 8–16 px tall). One accent colour family, never a rainbow.
- **Use:** quote cards, announcements, "one thing you need to know" posts.
  The bar is the brand signature: same position, same gradient on every post.
- **Spec:** bar gradient 2 stops (brand → brand-light, or brand → warm
  highlight); headline 64–80 px at 1080 wide; body 36–40 px; attribution
  32–36 px; watermark bottom-right. Contrast: bar is decoration (no text on
  it), so no ratio requirement — but text next to it must still pass §5.
- **Variants:** left-bar (editorial), top-bar (announcement), underline-bar
  (minimal). Works on all four feed canvases; on stories use a top bar inside
  the safe zone.

### Pattern 2 — Big-number / stat card

- **Look:** one enormous number as the hero (**120–200 px** at 1080 wide,
  condensed Black / heavy grotesque, e.g. Anton / Archivo Black), a short label
  under it ("of people…", "in 2026", "more engagement"), and one support line.
  The number is 2–3× the size of anything else on the card.
- **Use:** data, results, milestones, "X% of…", countdowns, price/promo
  figures. The most-saved format in carousel summary slides (§7).
- **Spec:** number 120–200 px; unit/suffix (% / × / $) at ~60% of the number
  size, same baseline; label 36–44 px SemiBold; support line 32–36 px;
  source line ("Source: …") 24–26 px muted at the bottom. One accent colour
  for the number, neutral for the rest. Centre or left align; never centre a
  number with a long label — left align keeps the decimal/unit readable.
- **Guardrail:** the number must be true and sourced. A stat card with a
  fabricated figure is the fastest way to lose trust; always render the source
  line when the number comes from external data.

### Pattern 3 — Question / poll card

- **Look:** a short, specific question as the headline (64–80 px), with **2–4
  answer options** rendered as pill/row choices (A/B/C/D or ①②③④), each row a
  rounded rectangle with a letter chip and 32–40 px option text. A small
  "Vote in the comments 👇" — no, avoid emoji-as-UI; use text: "Answer in the
  comments" — line at the bottom, 28–30 px.
- **Use:** engagement posts, "this or that", community decisions, quiz hooks
  that lead into a carousel ("Answer — then swipe for the result").
- **Spec:** question ≤ 12 words, 1–2 lines; options ≤ 6 words each; rows
  72–96 px tall with 16–20 px gaps; letter chips 40–48 px circles in accent
  colour; rows alternate subtle background tints (surface vs surface-muted)
  for scannability. On stories, options become tappable-looking rows in the
  middle safe zone; the question sits in the top third (§8).
- **Variants:** binary "This / That" split card (two halves, two colours);
  ranked list ("Rank these 1–4"); fill-in-the-blank ("I started ___ because…").

### Pattern 4 — Classic quote card (oversized quotation mark)

- **Look:** giant decorative `“` (120–200 px, accent colour) above centred
  quote text (70–90 px, §3a), short rule, bold author (32–40 px), source
  muted below, handle bottom-centre. The most evergreen viral format
  (rendermcp lists it alongside the tweet card as a core template).
- **Spec:** text block constrained to **85% of canvas width**; quote ≤ 20 words
  / 4 lines; one display face for the quote + one plain face for the author;
  highlight **one phrase** in accent colour (weight or colour change, not both
  — and never colour alone, §5). Serif (Playfair Display / Fraunces) for
  literary/reflective; heavy sans (Anton / Archivo Black) for punchy.
- **Variants:** dark-mode quote (white on near-black), photo-background quote
  (darkened/blurred photo + scrim, §5 rule 2), minimal quote (no mark, just
  large type + rule).

### Pattern 5 — X screenshot card

- Full spec in §9. Distinct template because its typography deliberately
  *breaks* the §3 rules (small UI-scale text, grey secondary text) to look like
  a real screenshot. Dark and light variants; avatar initial fallback when no
  avatar image is supplied (gradient circle + first initial).

### Pattern 6 — Seamless panorama carousel

- **Look:** one wide illustration/photo sliced across 2–3+ slides so a shape,
  line, or scene continues off the right edge of each slide and completes on
  the next. The bleed itself is the swipe cue (§7b) — no arrow needed.
- **Use:** journeys, timelines, before/after, "the full picture" reveals.
- **Spec:** design at N × 1080 wide (e.g. 3240 × 1350 for 3 slides), slice into
  1080-wide slides with **no gap**; keep each slide's own headline inside that
  slide's safe area (the panorama is the background layer, text is per-slide);
  keep the horizon/continuation line at a consistent y across slides. Works
  best at 1080×1350 (4:5) where the extra height gives the panorama room.

---

## 12. Sources — what was actually read

Research was done 2026-11-29 via public web search and one direct page fetch.
All sources below are public design/size guides; no logged-in or private content
was accessed.

**Canvas sizes & safe zones**

- Buffer — *Instagram Post Size Guide 2026* (fetched directly, 2026-11-29):
  https://buffer.com/resources/instagram-image-size/ — IG 1080×1080 / 1080×1350 /
  1080×566 / 1080×1920; story 250 px top/bottom; grid 3:4.
- Buffer — *Social Media Image Sizes in 2026* (search snippet):
  https://buffer.com/resources/social-media-image-sizes/ — FB 1080×1080 /
  1080×1350 / 1200×630, X 1600×900, story 1080×1920.
- Sked Social — *Instagram post size 2026*:
  https://skedsocial.com/blog/best-instagram-image-and-video-size-recommendations —
  4:5 default for API, 3:4 in-app only, story safe zone 14% top / 35% bottom / 6% sides.
- Sked Social — *X (Twitter) image size guide 2026*:
  https://skedsocial.com/blog/twitter-post-size-guide — 1200×675 / 1600×900,
  X publishes no official organic size.
- Iconosquare — *Instagram Post Size & Social Media Image Sizes for 2026*:
  https://www.iconosquare.com/blog/social-media-image-sizes — checked Nov 2026
  against platform help centres.
- Argil — *Instagram Story Dimensions: Size and Safe Zones 2026*:
  https://www.argil.ai/blog/instagram-story-dimensions — the three conflicting
  safe-zone figures (250/250 chrome, 250/340 guidance, 14%/35% ads) and the
  strictest-block rule (1080×1330).
- AspectFit — *Instagram Story Dimensions 2026*:
  https://aspectfitstudio.com/blog/instagram-story-dimensions-2026 — 1080×1420
  content area, 960×1320 conservative text area.
- Design.com.ua — *Instagram Story Size*:
  https://design.com.ua/design-sizes/instagram-story-size/ — verified Nov 17,
  2026 against Meta Ads Guide; "Instagram does not publish a safe zone for
  organic stories; 250 px is the working convention."
- Outfy — *Instagram Safe Zone Guide (2026)*:
  https://www.outfy.com/blog/instagram-safe-zone/

**X / Facebook / Open Graph sizes**

- MediaSizes — *Twitter/X Image Size*: https://mediasizes.com/twitter-image-size/
- Screensnap — *Twitter X Image Size 2026*:
  https://www.screensnap.pro/blog/twitter-image-size-guide
- Creobee — *Open Graph Image Size 2026*: https://www.creobee.com/sizes/open-graph-image
- OpenGraphImage — *OG Image Size*: https://opengraphimage.com/blog/og-image-sizes-specs-and-the-one-mistake-that-breaks-every-preview — 1000×500 safe zone inside 1200×630.
- ImageDimensions — *Open Graph Image Size: The 2026 Reference*:
  https://imagedimensions.com/guides/open-graph-image-size

**Typography, line length, contrast**

- W3C — *Understanding SC 1.4.3: Contrast (Minimum)*:
  https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html — 4.5:1 / 3:1.
- WebAIM — *Contrast and Color Accessibility*: https://webaim.org/articles/contrast/
- TypographyMaster — *Typography for Social Media*:
  https://www.typographymaster.com/guide/typography-for-social-media — headline
  48–96 px (ideal 64), subhead 24–40 px, story top 60%, 5% edge margin.
- Lumina — *Typography for Social Media: The Rules That Actually Matter in 2026*:
  https://app.lumina-os.com/blog/typography-social-media-rules-2026/ — minimums
  28–32 px headline / 18–22 px body at 1080 wide.
- Noondesk — *Type Hierarchy for Social Graphics*:
  https://www.noondesk.com/blog/type-hierarchy-for-social-graphics — 72–96 px
  headline / 36–44 px support / 26–30 px small print on 1080×1350; 60 px margin.
- aiCarousels — *Carousel Fonts, Text Size and Contrast*:
  https://www.aicarousels.com/blog/carousel-fonts — phone-scale math (1080 px ÷ 3),
  24/33/51/72 px ladder, WCAG large-text threshold ≈72 px on canvas.
- TypeSmith — *Top 10 Social Media Fonts*:
  https://typographysmith.com/font-recommendations/top-10-social-media-fonts —
  headlines 48–72 px, story text 36–60 px, body 24–32 px minimum.
- Wikipedia — *Line length* (Measure): https://en.wikipedia.org/wiki/Measure_(typography) —
  45–75 cpl, ideal 66.
- UXPin — *Optimal Line Length*: https://www.uxpin.com/studio/blog/optimal-line-length-for-readability/
- Typeyeah — *The Ideal Line Length*: https://typeyeah.com/learn/ideal-line-length/ —
  mobile reality 35–45 cpl.

**Quote cards, X cards, carousels, watermarks, Facebook captions**

- Coversin — *Instagram Quote Post Templates & the Big-Type Rule*:
  https://coversin.com/en/blog/en-quote-post-templates — quote 70–90 px, author
  32–40 px, brand 24–30 px, ≤ 20 words / 4 lines, verify attribution.
- Picbolt — *Quote Image Template*: https://www.picbolt.co/blogs/quote-image-template
- Creobee — *Instagram Quote Maker*: https://www.creobee.com/instagram-quote-maker
- agskills — *Social X Post Card* skill spec:
  https://www.agskills.dev/nexu-io/open-design/social-x-post-card — card anatomy,
  1280×720 / 1080×1080, colours `#0F1419` / `#1D9BF0` / `#536471`.
- zytool — *X Post Card*: https://www.zytool.top/tools/x-post-card/ — 1200-wide,
  K/M count formatting, impersonation warning.
- rendermcp templates list: https://www.rendermcp.com/llms.txt — tweet-card
  1200×675, quote-card 1080×1080.
- HSM University — *Carousels, infographics and data graphics*:
  https://www.hsmuniversity.org/us/course/cre-230-graphic-design-for-social/lesson-8-carousels-infographics-and-data-graphics — structure, cover, numbering, continuity.
- Postpane — *How to Make a Carousel Post*: https://www.postpane.com/blog/how-to-make-a-carousel-post —
  5–10 words cover, one idea per slide, one CTA, caption 125-char hook, hashtag limit 5.
- Scale4Presence — *How to Structure an Instagram Carousel Slide by Slide*:
  https://www.scale4presence.com/blog/instagram-carousel-structure/ — 10-slide plan,
  summary slide most-saved.
- PanoCollages — *How to Create Stunning Instagram Carousel Posts*:
  https://panocollages.com/blog/how-to-create-stunning-instagram-carousel-posts-in-5-steps —
  Later data: 5–10 words on slide 1 → +41% engagement; swipe cues → +30% completion.
- GridPeek — *How to Watermark Photos*: https://www.gridpeek.com/blog/how-to-watermark-photos-and-add-logo-to-social-media — bottom-right default, 120–180 px logo at 1080, avoid outer 5%.
- Toolz — *How to Watermark a Photo*: https://toolz.dev/blog/watermarker-guide —
  corner 50–80% opacity, 10–20% of short side; tiled 10–25%.
- FreeWatermarkCreator — *Watermark Placement Guide*:
  https://freewatermarkcreator.com/blog/watermark-placement-guide — bottom-centre
  for quotes/infographics.
- ProImageKit — *How to Add a Watermark to Instagram Photos*:
  https://www.proimagekit.com/blog/add-watermark-to-instagram-photos — 3–5% width,
  40–60% opacity, 2–3% margin; story watermark bottom-centre 10–15% up.
- Socialinsider — *Social Media Caption Length Best Practices Based On Data*:
  https://www.socialinsider.io/blog/social-media-caption-length-best-practices/ —
  22M FB posts; FB status < 30 words, Reels 30–60 words.
- socialk.it — *How to Write Facebook Captions*: https://socialk.it/en/blog/how-to-write-facebook-captions — ~477-char truncation, length framework by content type.

**Repo state checked:** `backend/media_engine/providers/phase2_templates.py`
(current 6 templates, sizes, and the existing `render_x_post_template` at
1200×675 with 24 px name font — note: that 24 px name is below the §9
recommendation of 30–34 px at 1200 wide and should be revisited by the
template-bank workstream).

### What could NOT be verified

- **X / Instagram / Facebook themselves:** x.com, instagram.com and facebook.com
  post pages are login-walled; no individual public post could be opened or
  measured directly. All X-card anatomy numbers come from card-generator tools
  and skill specs that reproduce X's UI, not from a live X page. The VM could
  not reach some hosts directly (known proxy limit); the Buffer IG guide was
  fetched directly, everything else is from search-result snippets of the
  sources above.
- **Meta's official docs:** Meta for Developers / Instagram Help Center pages
  were not fetched directly; sizes attributed to Meta (e.g. 1200×630 link
  minimum, story ad safe zone 14%/35%/6%) are as reported by Sked Social,
  Iconosquare, Argil and Design.com.ua, each claiming a check against Meta's
  docs in Oct–Nov 2026. The template-bank workstream should re-verify against
  Meta's Ads Guide / developer docs before locking the spec.
- **Instagram hashtag limit of 5** (Dec 2025 change, per Postpane): single-source,
  not independently confirmed.
- **Later's +41% / +30% carousel figures:** as cited second-hand by PanoCollages;
  the underlying Later study was not read.
- **Font-size numbers are design-practice consensus, not platform rules.** No
  platform publishes font sizes. The "comfortable" vs "minimum" schools disagree
  by ~2× on body text (18–22 px vs 33–51 px at 1080 wide); this document
  recommends the comfortable column and records the disagreement rather than
  hiding it. Final call: test renders on a real phone at feed size.
- **Facebook "viral text post" mechanics** (algorithm weighting, reach of
  plain-text vs image posts) are covered only by caption-length data and
  practitioner guides above — no controlled experiment was available.
- **3:4 (1080×1440) feed posts:** confirmed as in-app-only; whether Postiz or
  the Meta publishing API accepts it by the time the template bank ships should
  be re-checked.
