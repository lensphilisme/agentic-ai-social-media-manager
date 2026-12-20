# Arabic / Hebrew (RTL) text — where it renders, where it is dropped

Wave 11. Font binaries cannot ride the text-only push and renders
never download fonts, so RTL support uses **system fonts discovered
at runtime** plus Pillow's bundled libraqm for shaping.

## Pillow cards (quote / carousel / story / X post / template bank)

- Arabic and Hebrew runs are drawn **per run** in a system Noto face
  (`NotoSansArabic` / `NotoSansHebrew`, Regular or Bold to match the
  Latin face) at the same size, baseline-aligned, in visual bidi
  order. Mixed lines like `Hello مرحبا بالعالم world` or a fully
  Arabic line with Latin/digits both order correctly (simplified
  UAX #9: neutrals take the surrounding or paragraph direction).
- The Docker image installs Debian `fonts-noto-core`
  (`backend/Dockerfile`), which ships those faces under
  `/usr/share/fonts`. `AGENTIC_SYSTEM_FONT_DIRS` (path-separated)
  overrides the search directories on other hosts.
- Arabic needs libraqm (joining/shaping) — Pillow's wheel bundles
  it. Hebrew also works without raqm (clusters reversed manually).
- **Fallback, honestly:** if no usable system font is present (or
  no raqm for Arabic), that script's runs are **stripped** and the
  surrounding copy renders as before — no tofu boxes, no crash.
  `rtl_font_support()` in
  `backend/media_engine/providers/render_common.py` reports what
  the current host can really draw.
- Emoji/pictographs and bidi control characters are always
  stripped on cards. ZWNJ/ZWJ between Arabic letters are kept
  (real joining controls). Other RTL scripts (Syriac, Thaana,
  N'Ko, Adlam, …) are not yet supported and are stripped.

## Video captions

- Burned ASS captions keep Arabic/Hebrew: libass shapes bidi and
  falls back to the same system Noto fonts. Emoji are stripped.
- The gradient caption block (word-by-word highlight, LTR layout)
  and the FFmpeg `drawtext` watermark still strip RTL — use the
  ASS caption path for RTL video copy.

## Gateway health visibility

`GET /gateway/health`: every signed-in user sees the aggregate view
(status, message, pending/processing counts) used by the dashboard
stale row and the account panel. Detail fields (oldest wait ages,
last claimed/answered/activity times, stale threshold) describe
other users' activity timing and are **admin-only**
(`plan == "admin"`, session auth; API keys get the aggregate view).
The account panel omits the detail line for regular users.
