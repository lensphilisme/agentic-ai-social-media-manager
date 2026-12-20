from __future__ import annotations

from pydantic import BaseModel, Field

from backend.captions.style_override import CaptionStyleOverride


class Word(BaseModel):
    text: str
    start: float
    end: float
    probability: float = 0.0
    # Speaker label for the two-speaker caption modifier (spec T8).
    # None = unknown; values like "A"/"B" (or "speaker_a"/"speaker_b").
    speaker: str | None = None


class Segment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)


class Transcript(BaseModel):
    language: str | None = None
    duration: float = 0.0
    segments: list[Segment] = Field(default_factory=list)
    words: list[Word] = Field(default_factory=list)
    text: str = ""


class CaptionStyle(BaseModel):
    """Burn-in style (P0).

    New fields: ``template_key`` selects one of the 10 ASS templates in
    ``backend/captions/ass_templates.py`` (default ``hormozi_observed``);
    ``secondary_template_key`` (P5) is an optional second template used
    for specific caption groups — the finance two-system burn renders
    number/headline groups as ``finance_headline`` cards while the rest
    stay on the base track (``build_ass(group_template=...)``); None
    means a single-track burn. ``captions_mode`` is ``"captions"`` or
    ``"none"`` (visual-first clips get no captions at all — an explicit
    mode, not an error); ``trim_silence`` / ``remove_fillers`` enable
    the EDL edit pass (``backend/captions/edit.py``), off by default for
    backwards compatibility — the long→shorts pipeline enables them.

    Backwards compatibility: the old fields (``font_size``, ``color``,
    ``position``, ``max_chars_per_line``) still work. When they are left at
    their defaults the template drives the look; when a caller passes
    non-default legacy values, :meth:`resolve_template` maps them onto
    ``classic_line`` with those values (a 24 px legacy size is NOT carried
    over literally — classic_line at 1080x1920 is 54 px; see the mapping).
    """

    font_size: int = 24
    color: str = "FFFFFF"
    position: str = "bottom"  # bottom | top
    max_chars_per_line: int = 42
    template_key: str = "hormozi_observed"
    secondary_template_key: str | None = None
    # Caption style editor (user, 2026-11-30): a per-render override on
    # top of the template — font family, size scale, fill/stroke/highlight
    # colours, gradients. None = the AI/template default, whole. The
    # override is validated (unknown font / bad colour raises) and applied
    # in resolve_template(); gradients switch the burn to the PNG-overlay
    # path (see backend/captions/gradient.py).
    caption_override: CaptionStyleOverride | None = None
    captions_mode: str = "captions"  # captions | none
    trim_silence: bool = False
    remove_fillers: bool = False
    silence_threshold_s: float = 0.5
    # Template-bank watermark (DESIGN-SPECS §6b): handle text burned in as
    # an FFmpeg drawtext overlay, default ON and subtle (50% opacity),
    # bottom-right. Empty watermark_text = no watermark even when enabled.
    watermark_text: str = ""
    watermark_enabled: bool = True
    watermark_position: str = "bottom-right"  # bottom-right | bottom-center | bottom-left | top-right | top-left

    def resolve_template(self) -> "CaptionTemplate":
        """Return the ASS template for this style.

        Legacy override: if the caller set non-default legacy fields, they
        map onto classic_line (documented, not silent): font_size -> size
        ratio against a 1920 reference height, color -> primary, position
        bottom/top -> position.
        """
        from backend.captions.ass_templates import get_template

        legacy_touched = (
            self.font_size != 24
            or self.color.upper() != "FFFFFF"
            or self.position not in {"bottom", "top"}
            or self.max_chars_per_line != 42
        )
        if legacy_touched and self.template_key == "hormozi_observed":
            base = get_template("classic_line")
            template = base.model_copy(
                update={
                    "size_ratio": round(self.font_size / 1920, 4),
                    "primary": self.color,
                    "position": self.position,
                    "max_chars": self.max_chars_per_line,
                }
            )
        else:
            template = get_template(self.template_key)
        return self._apply_override(template)

    def _apply_override(self, template: "CaptionTemplate") -> "CaptionTemplate":
        """Apply the user's style override (if any) on top of a template.

        Only the fields the user set change. An unknown font family raises
        ValueError naming the available families — never a silent fallback.
        """
        override = self.caption_override
        if override is None or override.is_empty():
            return template
        from backend.captions.style_override import apply_override

        return apply_override(template, override)

    def resolve_secondary_template(self) -> "CaptionTemplate | None":
        """Return the per-group override template, or None.

        Raises for an unknown key — a bad secondary is a config error,
        never a silent single-track burn.
        """
        if not self.secondary_template_key:
            return None
        from backend.captions.ass_templates import get_template

        return get_template(self.secondary_template_key)

    @classmethod
    def for_niche(cls, db, niche: str | None) -> "CaptionStyle":
        """Return a style using the niche's caption template (P3).

        Looks up the niche in the pacing table; an unknown niche, a
        missing/unknown template key, or ``db=None`` all fall back to
        the default style (``hormozi_observed``) — existing default
        construction is unchanged. ``db`` is a SQLAlchemy session or
        None (None = defaults, e.g. in tests without a DB).
        """
        template_key = "hormozi_observed"
        if db is not None:
            try:
                from backend.orchestrator.pacing import get_pacing

                pacing = get_pacing(db, niche)
                candidate = (pacing.get("caption_template_key") or "").strip()
                if candidate:
                    from backend.captions.ass_templates import get_template

                    get_template(candidate)  # raises for unknown keys
                    template_key = candidate
            except Exception:
                template_key = "hormozi_observed"
        return cls(template_key=template_key)

    @classmethod
    def for_agent(cls, db, agent) -> "CaptionStyle":
        """Style for one agent: an applied A/B caption winner wins.

        Wave 5 auto-apply stores the winning caption template on the
        agent (``guardrails["caption_template_key"]``); that explicit
        measured choice outranks the niche pacing default. Without
        one, this is exactly :meth:`for_niche`.
        """
        try:
            from backend.wave5_features import agent_caption_template_key

            key = agent_caption_template_key(agent)
        except Exception:
            key = None
        if key:
            return cls(template_key=key)
        return cls.for_niche(db, getattr(agent, "niche", None))
