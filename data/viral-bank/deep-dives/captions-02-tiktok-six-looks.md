# Deep Dive 02 — TikTok's Six Caption Looks (Comparative Analysis)

**What this is:** a comparative breakdown of the six caption looks that cover most of
TikTok, from a single published survey — NOT from watching six videos. Each look is
described from the survey's definitions, with the survey's own suitability and
failure-mode notes.
**Source:** CapsAI, "TikTok Caption Styles: 6 Looks and How to Make Each One"
(capsai.co/blogs/top-trending-tiktok-caption-styles-and-how-to-create-them),
published 2025-07-27, read 2026-11-29. Supporting detail: ScribeStamp (word-by-word),
VideoWizardTools (karaoke), NemoVideo/BlitzCut (placement/fonts).
**Date found:** 2026-11-29.

## The six looks at a glance (CapsAI's table, reproduced)

| Style | What it looks like | Suits | Watch out for |
|---|---|---|---|
| Word-by-word | 1–3 words at a time, in step with speech | Hooks, comedy timing, fast talkers | Tiring over a full minute |
| Karaoke fill | Whole line visible, spoken word changes color | Tutorials, stories, longer talks | Highlight color too close to text color |
| Bold outline | Heavy capitals with thick dark stroke | Moving/busy backgrounds, gaming | Letters closing up at small sizes |
| Boxed | Text on solid bar or rounded pill | Bright footage, explainers, news-style | Wide boxes covering faces/products |
| Emoji | Emoji beside key words | Lifestyle, food, reactions, comedy | Emoji on every line becomes noise |
| Keyword color | One word per caption in a second color | Teaching, money, business advice | Highlighting a word that does not matter |

## Look-by-look breakdown

### 1. Word-by-word
- **Mechanics:** one to three words appear at a time, each as it is spoken. In TikTok's
  own editor this means one text box per word with "Text duration" set by hand —
  practical for a five-word hook, impractical for a whole video. In CapCut, auto
  captions plus a template whose preview shows single words.
- **Timing floor:** BBC subtitle guidance cited by CapsAI: ~0.3 s per word minimum.
- **When to use:** the hook in the first three seconds; comedy where timing IS the joke.
- **When not to:** over a full minute — viewers cannot read ahead, and it gets tiring.

### 2. Karaoke fill
- **Mechanics:** whole caption stays on screen; the spoken word changes color or grows.
  Viewers can read ahead and still see where the speaker is.
- **Color rule:** green or yellow on white works; pale yellow on white does not.
- **When to use:** tutorials, storytimes, anything past ~30 s.
- **Tool note:** TikTok's editor cannot do moving highlights without a stacked box per
  word; CapCut lists Glow / Highlight / Aesthetic styles plus "Style captions with AI".

### 3. Bold outline
- **Mechanics:** heavy capitals in white or a bright color, thick black stroke, often a
  drop shadow. The outline keeps text readable when the background changes shot to shot.
- **Failure mode:** a very thick outline on a small font fills in the counters of
  "e" and "a". Check at phone size, not desktop size.

### 4. Boxed
- **Mechanics:** text on a solid or semi-transparent bar, or a rounded pill behind each
  word. Most dependable contrast on white walls, snow, bright sky, product shots.
  RNID's TikTok caption guide asks for "sufficient contrast… so that it is easy for
  everyone to read" — a box is the simplest way to get it.
- **Failure mode:** wide boxes covering faces or products. Keep the box narrow.

### 5. Emoji
- **Mechanics:** an emoji next to or above the word it illustrates — 🔥 after "spicy",
  ⏰ after "in 5 minutes". In CapsAI's styles the emoji is a still image that scales in,
  not an animated one.
- **Rules:** on words that carry feeling, a few per video; never let an emoji replace a
  word sound-off viewers need.
- **When to use:** food, lifestyle, reaction, comedy. When not to: finance/authority.

### 6. Keyword color
- **Mechanics:** most of the caption white; one important word per caption in yellow,
  green or red. Helps teaching, finance and business advice, where one word carries
  the point.
- **Failure mode:** coloring a word because a tool chose it rather than because it
  matters, or coloring two words in one caption. CapsAI notes this is manual in
  TikTok and CapCut — 20+ edits over a 60-second video — which is exactly why our
  engine must automate it with the rules in the spec (§3).

## Placement applies to every look

- Right edge carries profile/like/comment/bookmark/share buttons; bottom carries
  username, post caption, sound info. A long post caption covers more of the frame.
- RNID: captions must not obscure the lips of anyone talking to camera.
- **Selection rule (CapsAI):** hook in the first 3 s → word-by-word; steady talk over
  30 s → karaoke fill; background keeps changing → bold outline; white/bright scenes
  → boxed. One style per video, ideally one per series.

## The font is a separate choice

TikTok's own font is TikTok Sans (free, SIL OFL; GitHub README: "the default font used
in millions of TikTok videos"). It does not cover Hindi, Bangla, Urdu or Arabic. Any of
the six looks can be built on another typeface; weight and contrast matter more than
the name. CapsAI's own styles: 30 total, 3 free; word-by-word = Ice (free), karaoke =
Tommy Soft / Story / Newsroom / Poppins Italic (free), boxed = Newsroom / Tommy Soft,
keyword = Glint / Focus (Pro, rule-chosen emphasis word).

## What to steal for our engine

The six-look taxonomy maps directly onto templates T1–T7 in
`docs/CAPTION-MONEYPRINTER-SPEC.md` (word-by-word → T1/T2, karaoke → T3, bold
outline → T2 variant, boxed → T6, emoji → §3 emoji rules, keyword → T1 accent mode).
The key product decision from this survey: the engine should pick ONE look per video
by category + length + background brightness, not offer all six at once.

## Limits

This is one survey's taxonomy, however well-evidenced. It is TikTok-specific; Reels
and Shorts skew slightly calmer (see the pacing deep dive). No videos were watched for
this analysis; the looks are described from the survey's text and the linked CapCut /
RNID guidance it cites.
