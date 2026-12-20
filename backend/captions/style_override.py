"""Caption style overrides — the user-editable layer over the AI-picked defaults.

A video template owns a caption look (its P0 ASS template: font, size,
fill, stroke, highlight colour — see ``backend/captions/ass_templates.py``).
The AI/template picks that look by default. A :class:`CaptionStyleOverride`
lets the user change any of it — font family (from the free Google Fonts
registry, ``backend/captions/fonts.py``), size, fill colour, stroke
(outline) colour and width, the keyword-highlight colour, and gradients
for the fill and/or the stroke.

Rules (user, 2026-11-30):
- The AI/template default always applies unless the user set a value; the
  user's choice wins for exactly the fields they set (``None`` = "keep the
  AI default for this field").
- "Reset to AI default" deletes the override — there is no stored copy of
  the default to go stale; the default is whatever the template says.
- An override never silently falls back: an unknown font family, a bad
  colour, or an out-of-range size raises ``ValueError`` naming the problem.
- Overrides are stored per influencer (``Agent.caption_styles``, a JSON
  dict keyed by video-template key, plus an optional ``"default"`` entry
  that applies to every template of that influencer) and threaded into the
  render as ``CaptionStyle.caption_override`` — see
  ``backend/captions/models.py``.
"""
from __future__ import annotations

import re

from pydantic import Field, field_validator

from backend.validation import StrictBaseModel

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

#: Size multiplier range for the editor slider (50%–200% of the template size).
SIZE_SCALE_MIN = 0.5
SIZE_SCALE_MAX = 2.0
#: Stroke width range, in px at the 1920 reference height.
STROKE_WIDTH_MIN = 0.0
STROKE_WIDTH_MAX = 12.0

GRADIENT_DIRECTIONS = ("vertical", "horizontal", "diagonal")


def validate_hex(value: str, *, field: str) -> str:
    """Normalise a colour to uppercase ``#RRGGBB`` or raise."""
    if not isinstance(value, str) or not _HEX_RE.match(value.strip()):
        raise ValueError(
            f"{field} must be a #RRGGBB hex colour, got {value!r}"
        )
    return value.strip().upper()


class GradientSpec(StrictBaseModel):
    """A two-colour linear gradient for a caption fill or stroke.

    ``color1`` is the start (top for vertical, left for horizontal,
    top-left for diagonal); ``color2`` is the end. ``enabled=False`` means
    "solid" — the plain colour field is used instead.
    """

    enabled: bool = False

    @field_validator("enabled", mode="before")
    @classmethod
    def _enabled_is_bool(cls, value):
        # Inside caption_styles dicts (wave 12): 0/1 is not a boolean.
        if not isinstance(value, bool):
            raise ValueError("gradient enabled must be true or false")
        return value
    color1: str = "#FFFFFF"
    color2: str = "#000000"
    direction: str = "vertical"  # vertical | horizontal | diagonal

    @field_validator("color1", "color2")
    @classmethod
    def _hex(cls, value: str) -> str:
        return validate_hex(value, field="gradient colour")

    @field_validator("direction")
    @classmethod
    def _direction(cls, value: str) -> str:
        if value not in GRADIENT_DIRECTIONS:
            raise ValueError(
                f"gradient direction must be one of {GRADIENT_DIRECTIONS}, got {value!r}"
            )
        return value


class CaptionStyleOverride(StrictBaseModel):
    """User overrides for one template's caption style.

    Every field is optional: ``None`` keeps the AI/template default for
    that field. ``size_scale`` multiplies the template's ``size_ratio``
    (1.0 = the template's own size). ``font_family`` is a family name from
    the font registry (``backend/captions/fonts.py``) — resolved to a file
    at render time, never stored as a path.
    """

    font_family: str | None = None
    size_scale: float | None = None
    fill: str | None = None
    stroke: str | None = None
    stroke_width: float | None = None
    highlight: str | None = None
    fill_gradient: GradientSpec = Field(default_factory=GradientSpec)
    stroke_gradient: GradientSpec = Field(default_factory=GradientSpec)

    @field_validator("font_family")
    @classmethod
    def _family(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if not name:
            raise ValueError("font_family must not be blank")
        return name

    @field_validator("size_scale")
    @classmethod
    def _size_scale(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if not SIZE_SCALE_MIN <= float(value) <= SIZE_SCALE_MAX:
            raise ValueError(
                f"size_scale must be {SIZE_SCALE_MIN}–{SIZE_SCALE_MAX}, got {value!r}"
            )
        return float(value)

    @field_validator("fill", "stroke", "highlight")
    @classmethod
    def _hex(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_hex(value, field="caption colour")

    @field_validator("stroke_width")
    @classmethod
    def _stroke_width(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if not STROKE_WIDTH_MIN <= float(value) <= STROKE_WIDTH_MAX:
            raise ValueError(
                f"stroke_width must be {STROKE_WIDTH_MIN}–{STROKE_WIDTH_MAX} px, "
                f"got {value!r}"
            )
        return float(value)

    def is_empty(self) -> bool:
        """True when nothing is overridden — the AI default applies whole."""
        return (
            self.font_family is None
            and self.size_scale is None
            and self.fill is None
            and self.stroke is None
            and self.stroke_width is None
            and self.highlight is None
            and not self.fill_gradient.enabled
            and not self.stroke_gradient.enabled
        )

    @property
    def has_gradient(self) -> bool:
        """True when any gradient is on — the render takes the PNG-overlay path."""
        return self.fill_gradient.enabled or self.stroke_gradient.enabled


def apply_override(base, override: "CaptionStyleOverride"):
    """Return a copy of a :class:`CaptionTemplate` with the override applied.

    Only the fields the user set change; everything else stays the
    template's own. The font family is resolved through the font registry
    (``backend/captions/fonts.py``) — an unknown family raises ValueError
    naming the available families. The returned template's ``key`` is the
    base key (it is still the same template, restyled), so the ASS style
    registry and the edit report keep referring to the right template.
    """
    from backend.captions.fonts import get_font

    updates: dict = {}
    if override.font_family is not None:
        entry = get_font(override.font_family)
        updates["font_file"] = entry.file
        updates["font_name"] = entry.family
    if override.size_scale is not None:
        updates["size_ratio"] = round(base.size_ratio * override.size_scale, 4)
    if override.fill is not None:
        updates["primary"] = override.fill
    if override.stroke is not None:
        updates["outline"] = override.stroke
    if override.stroke_width is not None:
        updates["outline_width"] = override.stroke_width
    if override.highlight is not None:
        updates["accent"] = override.highlight
    if not updates:
        return base
    return base.model_copy(update=updates)


def resolve_caption_styles(raw: dict | None) -> dict[str, CaptionStyleOverride]:
    """Validate a stored ``Agent.caption_styles`` dict.

    Keys are video-template keys (or ``"default"``); values are override
    dicts. Unknown keys are kept (a template may be added later) but
    invalid override values raise — a bad stored style is a config error,
    never a silent default.
    """
    out: dict[str, CaptionStyleOverride] = {}
    for key, value in (raw or {}).items():
        if value in (None, {}):
            continue
        if not isinstance(value, dict):
            raise ValueError(
                f"caption_styles[{key!r}] must be an object, got {value!r}"
            )
        out[str(key)] = CaptionStyleOverride.model_validate(value)
    return out


def override_for_template(
    styles: dict[str, CaptionStyleOverride] | None, template_key: str
) -> CaptionStyleOverride | None:
    """The override for one template: its own entry, else the ``"default"`` entry."""
    styles = styles or {}
    if template_key in styles:
        return styles[template_key]
    return styles.get("default")
