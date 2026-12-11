"""Niche bank loader (P4).

The bank is the single source of truth for every niche the system
knows: ``data/niches/bank.json`` (with ``bank.csv`` carrying the same
rows). A niche is a CHOICE the user makes when creating an
influencer/agent — nothing in the orchestrator or creation flow may
pick one for the user. If no niche is chosen, the agent has no niche
(empty string) and the global defaults apply.

This module owns:

- :func:`load_bank` — read + validate the JSON file (every row must
  carry all required fields, and its caption/hook keys must be real).
- :func:`get_niche` / :func:`search_bank` — lookups over the bank.
- :func:`check_bank_vs_seeds` — the 9 P3 pacing seeds
  (:data:`backend.orchestrator.pacing.SEEDS`) and the bank must agree
  on payoff/chapter/template/hook. A mismatch is reported, never
  silently fixed.
- :func:`check_pacing_table_drift` / :func:`ensure_bank_pacing` —
  the pacing table (:class:`backend.models.niche_pacing.NichePacing`)
  is what :func:`backend.orchestrator.pacing.get_pacing` reads, so a
  bank niche with non-default pacing needs a row there. Missing rows
  are seeded from the bank (source ``"seed"``); an existing row that
  disagrees with the bank is reported as drift and NEVER overwritten
  here — a measured/manual tune is not clobbered by re-seeding.
- :func:`reconcile_pacing_table` — the explicit, human-invoked repair:
  overwrites stored rows that drift from the bank with the bank's
  researched values (source ``"bank-reconciled"``). Never called at
  startup and never called by :func:`ensure_bank_pacing`.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from backend.captions.ass_templates import TEMPLATES
from backend.models.niche_pacing import NichePacing
from backend.orchestrator.carousel_hooks import HOOK_FORMULAS
from backend.orchestrator.pacing import GLOBAL_DEFAULTS, SEEDS

log = logging.getLogger(__name__)

BANK_PATH = Path(__file__).resolve().parents[2] / "data" / "niches" / "bank.json"

REQUIRED_FIELDS = (
    "id", "name", "description", "formats", "hook_style",
    "payoff_interval_s", "chapter_rhythm_s", "caption_template_key",
    "visual_style", "example_creators", "source", "difficulty",
    "difficulty_note",
)

VALID_FORMATS = {
    "short-video", "long-video", "carousel",
    "picture-text", "text", "story",
}

VALID_DIFFICULTIES = {"easy", "medium", "hard"}

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# Pacing fields the bank and the pacing table must agree on.
PACING_FIELDS = (
    "payoff_interval_s", "chapter_rhythm_s",
    "caption_template_key", "hook_style",
)


def _validate_row(row: dict, index: int) -> list[str]:
    errors: list[str] = []
    where = f"bank row {index} ({row.get('id') or 'no id'})"
    if not isinstance(row, dict):
        return [f"{where}: not an object"]
    for field in REQUIRED_FIELDS:
        if field not in row or row[field] in (None, ""):
            errors.append(f"{where}: missing required field {field!r}")
    if errors:
        return errors
    if not _ID_RE.match(str(row["id"])):
        errors.append(f"{where}: id {row['id']!r} is not a slug")
    if not isinstance(row["formats"], list) or not row["formats"]:
        errors.append(f"{where}: formats must be a non-empty list")
    elif not set(row["formats"]) <= VALID_FORMATS:
        errors.append(
            f"{where}: unknown formats "
            f"{sorted(set(row['formats']) - VALID_FORMATS)}"
        )
    if row["hook_style"] not in HOOK_FORMULAS:
        errors.append(
            f"{where}: unknown hook_style {row['hook_style']!r} "
            f"(known: {sorted(HOOK_FORMULAS)})"
        )
    if row["caption_template_key"] not in TEMPLATES:
        errors.append(
            f"{where}: unknown caption_template_key "
            f"{row['caption_template_key']!r} (known: {sorted(TEMPLATES)})"
        )
    for field in ("payoff_interval_s", "chapter_rhythm_s"):
        try:
            value = float(row[field])
        except (TypeError, ValueError):
            errors.append(f"{where}: {field} is not a number")
        else:
            if value <= 0:
                errors.append(f"{where}: {field} must be > 0")
    if not isinstance(row["example_creators"], list):
        errors.append(f"{where}: example_creators must be a list")
    if row["difficulty"] not in VALID_DIFFICULTIES:
        errors.append(
            f"{where}: difficulty {row['difficulty']!r} not in "
            f"{sorted(VALID_DIFFICULTIES)}"
        )
    return errors


def load_bank(path: str | Path | None = None) -> list[dict]:
    """Load and validate the niche bank. Raises ValueError on bad data."""
    bank_path = Path(path) if path is not None else BANK_PATH
    try:
        raw = json.loads(bank_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Niche bank not found at {bank_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Niche bank at {bank_path} is not valid JSON: {exc}") from exc
    rows = raw["niches"] if isinstance(raw, dict) else raw
    if not isinstance(rows, list) or not rows:
        raise ValueError("Niche bank has no niches")
    errors: list[str] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        errors.extend(_validate_row(row, i))
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            if row["id"] in seen:
                errors.append(f"bank row {i}: duplicate id {row['id']!r}")
            seen.add(row["id"])
    if errors:
        raise ValueError("Niche bank failed validation:\n" + "\n".join(errors))
    return rows


#: Caption styles in plain words, for UI text. The P0 caption keys (e.g.
#: "hormozi_classic") are internal identifiers — the API exposes the plain
#: label alongside the key so no frontend ever renders a key.
CAPTION_LABELS: dict[str, str] = {
    "bold_pop": "bold captions",
    "karaoke_fill": "karaoke captions",
    "clean_lower": "clean captions",
    "hormozi_classic": "bold captions",
    # Proposal 2: the watched default — white bold lowercase, yellow
    # only for money/quotes — is bold captions in plain words, same
    # as classic (the case differs, the weight does not).
    "hormozi_observed": "bold captions",
    "boxed": "boxed captions",
}


def caption_label(key: str) -> str:
    """Plain-words label for a caption template key (fallback: "captions")."""
    return CAPTION_LABELS.get((key or "").strip(), "captions")


def _with_label(row: dict) -> dict:
    out = dict(row)
    out["caption_label"] = caption_label(str(row.get("caption_template_key") or ""))
    return out


def get_niche(niche_id: str | None, *, bank: list[dict] | None = None) -> dict | None:
    """One bank row by id (slug, case-insensitive), or None."""
    key = (niche_id or "").strip().lower()
    if not key:
        return None
    for row in bank if bank is not None else load_bank():
        if row["id"] == key:
            return _with_label(row)
    return None


def search_bank(query: str | None, *, bank: list[dict] | None = None) -> list[dict]:
    """Bank rows whose id, name, or description contains ``query`` (case-insensitive)."""
    rows = bank if bank is not None else load_bank()
    q = (query or "").strip().lower()
    if not q:
        return [_with_label(r) for r in rows]
    return [
        _with_label(r) for r in rows
        if q in r["id"] or q in r["name"].lower() or q in r["description"].lower()
    ]


def check_bank_vs_seeds(*, bank: list[dict] | None = None) -> list[str]:
    """Mismatches between the 9 P3 pacing seeds and the bank.

    Returns a list of human-readable drift strings (empty = agree).
    Never fixes anything — the caller decides what to do with drift.
    """
    rows = {r["id"]: r for r in (bank if bank is not None else load_bank())}
    drift: list[str] = []
    for seed in SEEDS:
        row = rows.get(seed["niche"])
        if row is None:
            drift.append(f"seed niche {seed['niche']!r} is missing from the bank")
            continue
        for field in PACING_FIELDS:
            if float(row[field]) != float(seed[field]) if field.endswith("_s") else row[field] != seed[field]:
                drift.append(
                    f"{seed['niche']}: bank {field}={row[field]!r} != "
                    f"P3 seed {field}={seed[field]!r}"
                )
    return drift


def check_pacing_table_drift(db, *, bank: list[dict] | None = None) -> list[str]:
    """Mismatches between the bank and stored NichePacing rows.

    Only rows that exist in the table are compared; a missing row is
    not drift (see :func:`ensure_bank_pacing`). Empty = agree.
    """
    rows = bank if bank is not None else load_bank()
    drift: list[str] = []
    for niche in rows:
        stored = (
            db.query(NichePacing)
            .filter(NichePacing.niche == niche["id"])
            .one_or_none()
        )
        if stored is None:
            continue
        for field in PACING_FIELDS:
            stored_value = getattr(stored, field)
            bank_value = niche[field]
            same = (
                float(stored_value) == float(bank_value)
                if field.endswith("_s") else stored_value == bank_value
            )
            if not same:
                drift.append(
                    f"{niche['id']}: pacing table {field}={stored_value!r} != "
                    f"bank {field}={bank_value!r} (stored row kept, not overwritten)"
                )
    return drift


def ensure_bank_pacing(db, *, bank: list[dict] | None = None) -> list[str]:
    """Seed missing NichePacing rows for bank niches (source ``"seed"``).

    Only niches whose bank pacing differs from the global defaults get
    a row — a default-paced niche needs no row, ``get_pacing`` already
    falls back to the defaults for it. Existing rows are never touched.
    Returns the niche ids seeded. Logs a warning for any drift found
    (stored row disagrees with the bank); drift is reported, not fixed.
    """
    rows = bank if bank is not None else load_bank()
    seeded: list[str] = []
    for niche in rows:
        existing = (
            db.query(NichePacing)
            .filter(NichePacing.niche == niche["id"])
            .one_or_none()
        )
        if existing is not None:
            continue
        if all(
            float(niche[field]) == float(GLOBAL_DEFAULTS[field])
            if field.endswith("_s") else niche[field] == GLOBAL_DEFAULTS[field]
            for field in PACING_FIELDS
        ):
            continue
        db.add(NichePacing(
            niche=niche["id"],
            payoff_interval_s=float(niche["payoff_interval_s"]),
            chapter_rhythm_s=float(niche["chapter_rhythm_s"]),
            caption_template_key=niche["caption_template_key"],
            hook_style=niche["hook_style"],
            source="seed",
        ))
        seeded.append(niche["id"])
    if seeded:
        db.commit()
    for line in check_pacing_table_drift(db, bank=rows):
        log.warning("niche bank / pacing table drift: %s", line)
    return seeded


def reconcile_pacing_table(db, *, bank: list[dict] | None = None) -> list[dict]:
    """Fix stored NichePacing rows that drift from the bank, explicitly.

    The bank is the researched value — a stored row that disagrees with
    it (e.g. science payoff 42.0 vs the bank's 180.0) is overwritten with
    the bank's pacing fields and marked source ``"bank-reconciled"``.
    Returns one ``{niche, changed}`` dict per row fixed (empty = the
    table already matched the bank). This is the ONLY function that
    overwrites an existing row, and it is never called at startup or by
    :func:`ensure_bank_pacing` — drift is fixed when a human asks for it,
    not silently.
    """
    rows = bank if bank is not None else load_bank()
    fixed: list[dict] = []
    for niche in rows:
        stored = (
            db.query(NichePacing)
            .filter(NichePacing.niche == niche["id"])
            .one_or_none()
        )
        if stored is None:
            continue
        changed: list[str] = []
        for field in PACING_FIELDS:
            bank_value = niche[field]
            stored_value = getattr(stored, field)
            same = (
                float(stored_value) == float(bank_value)
                if field.endswith("_s") else stored_value == bank_value
            )
            if not same:
                setattr(
                    stored, field,
                    float(bank_value) if field.endswith("_s") else bank_value,
                )
                changed.append(field)
        if changed:
            stored.source = "bank-reconciled"
            fixed.append({"niche": niche["id"], "changed": changed})
    if fixed:
        db.commit()
        for item in fixed:
            log.warning(
                "niche bank / pacing table reconciled: %s (%s)",
                item["niche"], ", ".join(item["changed"]),
            )
    return fixed


def log_bank_consistency(db=None) -> list[str]:
    """Startup-time consistency check: log a warning per drift line.

    Returns the drift lines (empty = bank, seeds, and pacing table
    agree). Never raises and never writes — a drift must be fixed by
    a human, not silently overwritten at startup.
    """
    try:
        drift = check_bank_vs_seeds()
        if db is not None:
            drift.extend(check_pacing_table_drift(db))
    except Exception as exc:  # bank unreadable: warn, don't kill startup
        log.warning("niche bank consistency check failed: %s", exc)
        return [f"bank check failed: {exc}"]
    for line in drift:
        log.warning("niche bank drift: %s", line)
    return drift
