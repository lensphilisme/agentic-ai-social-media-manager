"""MoneyPrinterTurbo overlay config — our §6 defaults (P1).

Source of truth for the spec table in
``docs/CAPTION-MONEYPRINTER-SPEC.md`` §6: every value MPT ships with that
we change, in one place, so the render path can import it instead of
re-stating MPT's generic defaults. The vendored MPT copy is NOT edited
to carry these values (its ``config.example.toml`` only gains a
commented reference — see ``vendor/MoneyPrinterTurbo/PATCHES.md``);
our video path applies this overlay on top of whatever MPT loads.

Font note (P0, recorded honestly): the spec wants Montserrat Black for
the Hormozi templates, but the bundled ``Montserrat.ttf`` is a variable
font that renders thin in libass and no Montserrat-Black file exists,
so the P0 templates use Archivo Black
(``backend/media_engine/fonts/ArchivoBlack-Regular.ttf``) as the
stand-in. ``font_name`` below therefore resolves through the P0
template registry (``backend/captions/ass_templates.py``), never to an
MPT ``resource/fonts`` file that does not exist.
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# §6 config table — MPT default -> our new default.
# ---------------------------------------------------------------------------
MPT_DEFAULTS: dict = {
    # Subtitles: sentence-mode size-60 YaHei is the generic tell.
    "subtitle_display_mode": "word_by_word",
    "subtitle_animation": "pop_spring",
    # Pop/spring constants already in MPT code (video.py):
    # 0.18 s spring, 1.35x overshoot cap.
    "subtitle_pop_duration_s": 0.18,
    "subtitle_pop_overshoot_max": 1.35,
    "font_name": "Montserrat-Black",  # per influencer; P0 stand-in: Archivo Black
    "font_name_fallback": "Anton",
    "font_size": 100,  # 0.052 x 1920, Hormozi size; matches P0 T1
    "font_size_ratio": 0.052,
    "stroke_width": 5.0,  # ~10 px at 1920h
    "stroke_color": "#000000",
    "text_fore_color": "#FFFFFF",
    "keyword_accent": "#FFD93D",  # one keyword per group, P0 §3 rules
    # Position: bottom is platform UI. two_thirds_bottom == 65% from top
    # (MPT computes y = (H - clip_h) / 3); P0 margin_v_ratio 0.35 from
    # bottom is the same placement.
    "subtitle_position": "two_thirds_bottom",
    "custom_position": 65.0,  # % from top when position == "custom"
    "subtitle_background_enabled": False,  # true only for T6 bright footage
    # Audio.
    "bgm_volume": 0.2,  # base only — ducking is mandatory, see below
    "bgm_ducking": True,
    "bgm_duck_threshold": 0.02,  # sidechaincompress threshold
    "bgm_duck_ratio": 8.0,
    "bgm_duck_attack_ms": 100,
    "bgm_duck_release_ms": 500,
    "bgm_ducked_level": 0.2,  # music 100% -> 20% under speech, never 0%
    # Voice.
    "voice_rate": 1.0,  # base; per-sentence variation 0.95-1.05
    "voice_rate_min": 0.95,
    "voice_rate_max": 1.05,
    "voice_provider_preference": ["kokoro", "edge"],
    "voice_default": "af_heart",  # Kokoro voice id; one per influencer
    # Assembly.
    "video_transition_mode": None,  # hard cuts only; ZoomIn for emphasis
    "video_transition_emphasis": "ZoomIn",
    "max_clip_duration": 5,  # upper clamp only — see variable durations
    "video_concat_mode": "sequential",  # by script order, unique clips only
    "unique_clips_only": True,
}

# §4.4 hold table (seconds) — variable clip duration clamps here, not to
# a fixed max_clip_duration. Keyed by clip kind.
HOLD_TABLE: dict[str, tuple[float, float]] = {
    "talking_head": (2.0, 4.0),
    "standard": (2.0, 5.0),
    "simple_object": (1.5, 3.0),
    "impact": (0.5, 1.5),
    "establishing": (2.0, 6.0),
    "emotional": (4.0, 8.0),
    "photo": (3.0, 8.0),
    "screenshot": (4.0, 10.0),
    "chart": (5.0, 12.0),
}
DEFAULT_HOLD_KIND = "standard"
#: Sentence duration + this many seconds of hold before clamping.
VARIABLE_CLIP_HOLD_S = 0.5

# §4.5 music BPM by category (instrumental only under voice).
BPM_BY_CATEGORY: dict[str, tuple[int, int]] = {
    "calm": (60, 80),
    "standard": (90, 110),
    "upbeat": (120, 140),
    "educational": (70, 90),
    "entertainment": (110, 130),
    "finance": (70, 90),
    "motivation": (110, 130),
    "news": (90, 110),
    "story": (60, 80),
}
DEFAULT_BPM_CATEGORY = "standard"

# Mix targets (§4.5): dialogue -14 LUFS integrated, peak <= -1.5 dBTP;
# music bed 18-20 dB below dialogue; SFX -18 to -12 dB.
MIX_TARGETS: dict = {
    "dialogue_lufs": -14.0,
    "peak_db_tp": -1.5,
    "music_below_dialogue_db": 18.0,
}

# §6.7 post-render gate: below this, output goes to review, not publish.
POST_RENDER_MIN_SCORE = 60
# §6.5 script gate: same threshold as the P0 judge (score_draft, 60).
SCRIPT_MIN_SCORE = 60

# One consistent voice per influencer (spec §6.4). Kokoro voice ids;
# record the id per influencer — never silently switch voices mid-video.
# New influencers default to af_heart until the user picks one.
INFLUENCER_VOICES: dict[str, str] = {
    "default": "af_heart",
}

#: P1 overlay TOML shipped next to this module (human-readable copy of
#: the table above, for MPT operators / future config.toml generation).
OVERLAY_TOML_PATH = Path(__file__).resolve().parent / "moneyprinter.toml"


def mpt_video_params(*, template_key: str = "hormozi_observed") -> dict:
    """Keyword args matching MPT ``VideoParams`` fields, with §6 values.

    Our render path passes these wherever it talks to MPT-shaped
    parameters, so the MPT defaults (sentence/60px/YaHei/random/5s
    fixed/static 0.2 BGM) can never leak back in through a default.
    ``template_key`` selects the P0 ASS template (which carries the
    font/size/stroke/position); the flat values below are the same
    numbers expressed the way MPT's schema expects them.
    """
    from backend.captions.ass_templates import get_template

    template = get_template(template_key)
    return {
        "subtitle_display_mode": MPT_DEFAULTS["subtitle_display_mode"],
        "subtitle_animation": MPT_DEFAULTS["subtitle_animation"],
        "font_name": template.font_name,
        "font_size": round(1920 * template.size_ratio),
        "stroke_width": template.outline_width,
        "stroke_color": template.outline,
        "text_fore_color": template.primary,
        "keyword_accent": template.accent or MPT_DEFAULTS["keyword_accent"],
        "subtitle_position": MPT_DEFAULTS["subtitle_position"],
        "custom_position": MPT_DEFAULTS["custom_position"],
        "subtitle_background_enabled": MPT_DEFAULTS["subtitle_background_enabled"],
        "bgm_volume": MPT_DEFAULTS["bgm_volume"],
        "voice_rate": MPT_DEFAULTS["voice_rate"],
        "video_transition_mode": MPT_DEFAULTS["video_transition_mode"],
        "video_concat_mode": MPT_DEFAULTS["video_concat_mode"],
        "video_clip_duration": MPT_DEFAULTS["max_clip_duration"],
        "template_key": template_key,
    }


def bpm_for_category(category: str | None) -> tuple[int, int]:
    """BPM range for a category (§4.5); unknown categories get standard."""
    return BPM_BY_CATEGORY.get((category or "").strip().lower(), BPM_BY_CATEGORY[DEFAULT_BPM_CATEGORY])


def voice_for_influencer(influencer: str | None) -> str:
    """The one consistent voice id for an influencer (spec §6.4)."""
    if not influencer:
        return INFLUENCER_VOICES["default"]
    return INFLUENCER_VOICES.get(influencer.strip(), INFLUENCER_VOICES["default"])
