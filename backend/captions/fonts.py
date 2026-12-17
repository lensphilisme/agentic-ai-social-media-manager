"""Free Google Fonts registry for caption styles.

The renderers never fetch a font at render time: every font used in a
burn is a local file under ``backend/media_engine/fonts/`` (OFL-1.1),
mirrored to ``frontend/web/public/fonts/`` for the browser-side Satori
renderer. This module is the single source of truth for which families
exist and which file each one is.

- :func:`scan_fonts` reads the directory and parses each TTF's ``name``
  table (no fontTools dependency — a small struct-based parser; nameID 16
  typographic family preferred, nameID 1 family as fallback).
- :func:`get_font` resolves a family name to its file, raising a clear
  error (with the available families) for unknown names — never a silent
  fallback to another font.
- :func:`add_google_font` adds a new OFL family by name: it fetches the
  family's ``METADATA.pb`` from the google/fonts GitHub repo, refuses
  anything that is not OFL-licensed, downloads the Regular file, verifies
  the font magic bytes and the parsed family name, and registers the file
  in both font dirs + the README record. A name that is not in google/fonts
  (or a failed download) raises a clear error — nothing is half-registered.
"""
from __future__ import annotations

import re
import struct
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from backend.captions.ass_templates import FONTS_DIR

FRONTEND_FONTS_DIR = (
    Path(__file__).resolve().parents[2] / "frontend" / "web" / "public" / "fonts"
)
FONTS_README = FONTS_DIR / "README.md"

#: google/fonts GitHub repo (raw) — the same source the bundled fonts were
#: fetched from (see fonts/README.md). No API key needed.
_GOOGLE_FONTS_RAW = "https://raw.githubusercontent.com/google/fonts/main"
_USER_AGENT = "agentic-ai-social-media-manager/1.0 (caption font registry)"

# nameID 16 = typographic family (preferred), 1 = family name.
_NAME_ID_TYPOGRAPHIC_FAMILY = 16
_NAME_ID_FAMILY = 1

_TTF_MAGIC = (b"\x00\x01\x00\x00", b"true", b"OTTO")

#: Download caps: METADATA.pb is a few KB; a single Regular TTF is well
#: under 10 MB. Anything larger is refused before it touches disk.
MAX_METADATA_BYTES = 256 * 1024
MAX_FONT_BYTES = 10 * 1024 * 1024


class FontEntry(BaseModel):
    """One registered font family."""

    family: str
    file: str
    variable: bool = False
    source: str = "bundled"  # bundled | google-fonts
    licence: str = "OFL-1.1"


def _decode_name_record(platform_id: int, encoding_id: int, raw: bytes) -> str:
    if platform_id == 3 and encoding_id in (0, 1, 10):
        return raw.decode("utf-16-be", errors="replace")
    if platform_id == 0:
        return raw.decode("utf-16-be", errors="replace")
    if platform_id == 1 and encoding_id == 0:
        return raw.decode("mac_roman", errors="replace")
    return raw.decode("utf-16-be", errors="replace")


def parse_ttf_family(path: str | Path) -> str | None:
    """Parse the family name out of a TTF/OTF ``name`` table.

    Returns None when the file has no usable name table (not a font, or
    a TTC collection — the bundled fonts are all single TTFs).
    """
    data = Path(path).read_bytes()
    if len(data) < 12 or data[:4] not in _TTF_MAGIC:
        return None
    (num_tables,) = struct.unpack(">H", data[4:6])
    name_offset = name_length = None
    for i in range(num_tables):
        off = 12 + i * 16
        if off + 16 > len(data):
            break
        tag = data[off:off + 4]
        table_off, table_len = struct.unpack(">II", data[off + 8:off + 16])
        if tag == b"name":
            name_offset, name_length = table_off, table_len
            break
    if name_offset is None:
        return None
    table = data[name_offset:name_offset + name_length]
    if len(table) < 6:
        return None
    _fmt, count, string_offset = struct.unpack(">HHH", table[:6])
    candidates: dict[int, str] = {}
    for i in range(count):
        rec_off = 6 + i * 12
        if rec_off + 12 > len(table):
            break
        platform_id, encoding_id, _lang, name_id, length, offset = struct.unpack(
            ">HHHHHH", table[rec_off:rec_off + 12]
        )
        if name_id not in (_NAME_ID_TYPOGRAPHIC_FAMILY, _NAME_ID_FAMILY):
            continue
        start = string_offset + offset
        raw = table[start:start + length]
        try:
            text = _decode_name_record(platform_id, encoding_id, raw).strip()
        except Exception:
            continue
        if text:
            candidates.setdefault(name_id, text)
    return candidates.get(_NAME_ID_TYPOGRAPHIC_FAMILY) or candidates.get(
        _NAME_ID_FAMILY
    )


def _is_variable(path: str | Path) -> bool:
    data = Path(path).read_bytes()
    if len(data) < 12:
        return False
    (num_tables,) = struct.unpack(">H", data[4:6])
    for i in range(num_tables):
        off = 12 + i * 16
        if off + 16 > len(data):
            break
        if data[off:off + 4] == b"fvar":
            return True
    return False


def _file_preference(file: str) -> tuple[int, str]:
    """Rank files for one family: plain Regular first, then Italic, then Bold.

    A family ships several files (IBM Plex Mono Regular/Bold, Source Serif 4
    regular/italic); the registry must return the Regular as the default —
    alphabetical order would pick Bold first.
    """
    lower = file.lower()
    if "italic" in lower:
        return (2, file)
    if "bold" in lower:
        return (1, file)
    return (0, file)


def scan_fonts() -> list[FontEntry]:
    """All registered families, from the files actually on disk.

    One entry per family — when a family ships several files, the Regular
    is the entry (Bold/Italic siblings are still on disk for libass to
    pick when a style asks for them).
    """
    out: list[FontEntry] = []
    if not FONTS_DIR.is_dir():
        return out
    by_family: dict[str, list[Path]] = {}
    for path in sorted(FONTS_DIR.glob("*.ttf")):
        family = parse_ttf_family(path)
        if not family:
            continue
        by_family.setdefault(family, []).append(path)
    for family in sorted(by_family):
        paths = sorted(by_family[family], key=lambda p: _file_preference(p.name))
        path = paths[0]
        out.append(
            FontEntry(
                family=family,
                file=path.name,
                variable=_is_variable(path),
                source="bundled",
                licence="OFL-1.1",
            )
        )
    return out


def list_fonts() -> list[dict]:
    """Registry entries for the API / UI (family, file, variable, licence)."""
    return [entry.model_dump() for entry in scan_fonts()]


def get_font(family: str) -> FontEntry:
    """Resolve a family name to its file, or raise naming the available families."""
    wanted = (family or "").strip().lower()
    entries = scan_fonts()
    for entry in entries:
        if entry.family.lower() == wanted:
            return entry
    available = ", ".join(sorted(e.family for e in entries))
    raise ValueError(
        f"Unknown caption font {family!r}. Available: {available}"
    )


def font_path(family: str) -> Path:
    """Local file for a family name (raises for unknown families)."""
    return FONTS_DIR / get_font(family).file


def _http_get(url: str, *, timeout: int = 30, max_bytes: int = MAX_FONT_BYTES) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError(f"Download exceeds the {max_bytes // (1024 * 1024)} MB cap for {url}")
            return data
    except urllib.error.HTTPError as exc:
        raise ValueError(f"Download failed ({exc.code}) for {url}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"Could not reach {url}: {exc.reason}") from exc
    except OSError as exc:
        # Timeouts (and other socket errors) can escape urlopen unwrapped
        # — e.g. a stall during resp.read() raises TimeoutError directly,
        # not URLError. A failed download is a ValueError here (the route
        # maps it to 400), never a 500.
        raise ValueError(f"Could not reach {url}: {exc}") from exc


def _metadata_dir(family: str) -> str:
    """google/fonts directory for a family name (lowercase, no spaces)."""
    return re.sub(r"[^a-z0-9]", "", family.lower())


_METADATA_FONT_RE = re.compile(
    r"fonts\s*\{(.*?)\}", re.DOTALL
)
_FIELD_RE = re.compile(r"(\w+)\s*:\s*\"([^\"]*)\"")


def _pick_metadata_font(metadata: str) -> tuple[str, str]:
    """Pick the Regular file out of a METADATA.pb, returning (filename, full_name).

    Raises for a non-OFL licence. Prefers style normal + weight 400;
    falls back to the first listed font.
    """
    fields = dict(_FIELD_RE.findall(metadata))
    if fields.get("license", "").upper() != "OFL":
        raise ValueError(
            "Refusing to add a non-OFL font — only SIL Open Font License "
            f"families can be bundled (licence in METADATA.pb: "
            f"{fields.get('license')!r})"
        )
    blocks = _METADATA_FONT_RE.findall(metadata)
    parsed: list[dict] = []
    for block in blocks:
        parsed.append(dict(_FIELD_RE.findall(block)))
    if not parsed:
        raise ValueError("METADATA.pb lists no font files")
    for entry in parsed:
        if entry.get("style", "normal") == "normal" and entry.get("weight") == "400":
            return entry["filename"], entry.get("name", entry["filename"])
    first = parsed[0]
    return first["filename"], first.get("name", first["filename"])


def _validate_font_filename(filename: str) -> str:
    """The METADATA.pb filename must be a bare font basename.

    It is joined onto the shared font directories, so any path separator,
    parent reference, or non-font suffix is refused outright.
    """
    name = (filename or "").strip()
    if (
        not name
        or name != Path(name).name
        or "/" in name
        or "\\" in name
        or name in {".", ".."}
        or Path(name).suffix.lower() not in {".ttf", ".otf"}
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name)
    ):
        raise ValueError(f"Refusing unsafe font filename {filename!r}")
    return name


def add_google_font(
    family: str, *, http_get=None
) -> FontEntry:
    """Add a free Google Font family by name and register it.

    Fetches ``ofl/<dir>/METADATA.pb`` from google/fonts, requires an OFL
    licence, downloads the Regular file, verifies the magic bytes and the
    parsed family name, and saves it to ``backend/media_engine/fonts/``
    and ``frontend/web/public/fonts/``. The README record is appended.
    Returns the new registry entry. Raises ValueError for an unknown
    family, a non-OFL licence, or a failed download — nothing is written
    on failure.
    """
    name = (family or "").strip()
    if not name:
        raise ValueError("Provide a Google Font family name, e.g. 'Bebas Neue'")
    existing = {e.family.lower() for e in scan_fonts()}
    if name.lower() in existing:
        return get_font(name)
    get = http_get or _http_get
    directory = _metadata_dir(name)
    metadata_url = f"{_GOOGLE_FONTS_RAW}/ofl/{directory}/METADATA.pb"
    try:
        raw_metadata = get(metadata_url)
        if len(raw_metadata) > MAX_METADATA_BYTES:
            raise ValueError(f"METADATA.pb for {name!r} exceeds the size cap")
        metadata = raw_metadata.decode("utf-8", errors="replace")
    except ValueError as exc:
        raise ValueError(
            f"Unknown Google Font {name!r} — no family {directory!r} in "
            f"google/fonts (ofl/). Check the spelling on Google Fonts."
        ) from exc
    filename, _full = _pick_metadata_font(metadata)
    filename = _validate_font_filename(filename)
    file_url = f"{_GOOGLE_FONTS_RAW}/ofl/{directory}/{filename}"
    try:
        font_bytes = get(file_url)
    except ValueError as exc:
        raise ValueError(f"Could not download {name!r} ({filename}): {exc}") from exc
    if len(font_bytes) > MAX_FONT_BYTES:
        raise ValueError(
            f"Downloaded font for {name!r} exceeds the "
            f"{MAX_FONT_BYTES // (1024 * 1024)} MB cap — not registered"
        )
    if not font_bytes[:4] in _TTF_MAGIC:
        raise ValueError(
            f"Downloaded file for {name!r} is not a font "
            f"(magic bytes {font_bytes[:4]!r})"
        )
    target = FONTS_DIR / filename
    target.write_bytes(font_bytes)
    parsed_family = parse_ttf_family(target)
    if not parsed_family:
        target.unlink(missing_ok=True)
        raise ValueError(
            f"Downloaded file for {name!r} has no readable family name — "
            "not registered"
        )
    if FRONTEND_FONTS_DIR.is_dir():
        (FRONTEND_FONTS_DIR / filename).write_bytes(font_bytes)
    _record_in_readme(parsed_family, filename, directory)
    return FontEntry(
        family=parsed_family,
        file=filename,
        variable=_is_variable(target),
        source="google-fonts",
        licence="OFL-1.1",
    )


def _record_in_readme(family: str, filename: str, directory: str) -> None:
    """Append the new font to the fonts README record (idempotent)."""
    if not FONTS_README.exists():
        return
    text = FONTS_README.read_text(encoding="utf-8")
    if filename in text:
        return
    line = (
        f"- {family} — OFL-1.1 — "
        f"https://github.com/google/fonts/tree/main/ofl/{directory} — "
        f"`{filename}` (added via the caption style editor)\n"
    )
    FONTS_README.write_text(
        text.rstrip("\n") + "\n" + line, encoding="utf-8"
    )
