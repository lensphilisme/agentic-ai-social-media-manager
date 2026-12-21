"""Hook library (Wave 7 content round 5): the viral bank's opening
lines, surfaced as reusable *patterns* for Studio captions/scripts
and the agent wizard.

Honesty rules (same contract as the wave-3D inspiration topics):
- The bank's ``hook`` is a real creator's opening line. It is shown
  for study, always with creator + platform + source URL credit.
- Insert never pastes that line into a caption/script. It inserts an
  editable fill-in template for the hook's pattern (``[your topic]``
  placeholders the author must replace), so what publishes is the
  author's own words. The credit travels in the API response / UI,
  and the wizard variant records the credit in the agent's
  instructions alongside an explicit do-not-copy note.
- Rows without a hook are not in the library (328 of 1,988 bank rows
  carry one today, 314 after de-duplicating repeated lines); counts
  in the response say so instead of padding.
"""
from __future__ import annotations

import re
from collections import Counter

from backend.workspace_features import (
    find_viral_entry,
    load_viral_bank,
    viral_entry_id,
    viral_entry_public,
)

# Ordered: first match wins, so specific shapes beat generic ones.
_PATTERNS: list[tuple[str, str, str, re.Pattern]] = [
    ("mistake_warning", "Mistake / warning",
     "Stop making this mistake with [your topic] — do [the fix] instead.",
     re.compile(r"\b(stop|never|mistake|wrong|avoid|don'?t (do|make|buy|use)|"
                r"warning|ruin|killing your|deja de|nunca|error|evita|"
                r"no hagas|sispann|janm|erè|evite|pa fè)\b", re.I)),
    ("number_list", "Number list",
     "[Number] [things/lessons] about [your topic] I wish I knew sooner:",
     re.compile(r"^\s*(\d+|three|five|seven|ten|tres|cinco|siete|diez|"
                r"twa|senk|sèt|dis)\b|\b\d+\s+(things|ways|"
                r"tips|reasons|mistakes|lessons|rules|signs|cosas|maneras|"
                r"consejos|razones|errores|lecciones|reglas|bagay|fason|"
                r"konsèy|rezon|leson|règ)\b|"
                r"\b(tips|guide|advice|guía|consejos|gid|konsèy)\b", re.I)),
    ("how_to", "How-to promise",
     "How to [get the result] with [your topic] — even if [the obstacle].",
     re.compile(r"\b(how (to|i|we|you)|cómo|cómo hacer|kijan|kijan pou)\b", re.I)),
    ("challenge", "Challenge / streak",
     "Day [1] of [your challenge] — here's what happened:",
     re.compile(r"\b(day\s+\d+|for\s+\d+\s+days|challenge|día\s+\d+|"
                r"durante\s+\d+\s+días|reto|jou\s+\d+|pandan\s+\d+\s+jou|defi)\b", re.I)),
    ("before_after", "Before / after",
     "Before: [the starting point]. After [the change]: [the result].",
     re.compile(r"\bbefore\b.*\bafter\b|\bantes\b.*\bdespués\b|"
                r"\banvan\b.*\bapre\b|\b(transformation|transformación|"
                r"transfòmasyon)\b|\bglow.?up\b", re.I)),
    ("curiosity_gap", "Curiosity gap",
     "Nobody talks about this side of [your topic] — watch till the end.",
     re.compile(r"\b(nobody|no one|secret|hidden|truth about|what happens|"
                r"you won'?t believe|wait for it|the real reason|nadie|"
                r"secreto|oculto|la verdad|qué pasa|no vas a creer|"
                r"pèsonn|sekrè|kache|verite|kisa k ap pase|"
                r"ou p ap kwè)\b", re.I)),
    ("question", "Direct question",
     "What would you do if [the situation in your topic]?",
     re.compile(r"\?\s*$|^\s*[¿¡]?\s*(what|why|how|when|who|would you|have you|"
                r"did you|can you|qué|por qué|cómo|cuándo|quién|"
                r"kisa|poukisa|kijan|kilè|ki moun|èske)\b", re.I)),
    ("comparison", "Comparison / versus",
     "[Option A] vs [Option B] — the difference nobody shows you:",
     re.compile(r"\bvs\.?\b|\b(versus|better than|compared to|"
                r"mejor que|comparado con|pi bon pase|konpare ak)\b", re.I)),
    ("personal_story", "Personal story",
     "I [did the thing] — and [the unexpected result] changed everything.",
     re.compile(r"\b(i|i'm|i've|we|my|yo|nosotros|mi|mwen|nou|pa m)\b", re.I)),
    ("bold_claim", "Bold claim",
     "[Your topic] is [the bold claim] — here's the proof:",
     re.compile(r"\b(is|are|was|will|best|everyone should|#1)\b", re.I)),
]

_FALLBACK = ("opening_line", "Opening line",
             "[Your strongest opening line about your topic] — then deliver on it:")

PATTERN_LABELS = {key: label for key, label, _t, _r in _PATTERNS}
PATTERN_LABELS[_FALLBACK[0]] = _FALLBACK[1]
PATTERN_TEMPLATES = {key: template for key, _l, template, _r in _PATTERNS}
PATTERN_TEMPLATES[_FALLBACK[0]] = _FALLBACK[2]


def classify_hook(hook: str) -> str:
    """Pattern key for an opening line (deterministic, no AI call)."""
    text = " ".join(str(hook or "").split())
    for key, _label, _template, regex in _PATTERNS:
        if regex.search(text):
            return key
    return _FALLBACK[0]


def hook_public(row: dict) -> dict:
    public = viral_entry_public(row)
    hook = " ".join(str(row.get("hook") or "").split())
    pattern = classify_hook(hook)
    return {
        "id": public["id"],
        "hook": hook,
        "pattern": pattern,
        "pattern_label": PATTERN_LABELS[pattern],
        "template": PATTERN_TEMPLATES[pattern],
        "creator": public["creator"],
        "platform": public["platform"],
        "category": public["category"],
        "format": public["format"],
        "title": public["title"],
        "url": public["url"],
        "why_it_worked": public["why_it_worked"],
        "view_count": public["view_count"],
        "credit": public["credit"],
        "usage_note": (
            "Study example — insert adds the editable pattern template, "
            "not this creator's line. Fill in the [brackets] in your "
            "own words."),
    }


def _hook_rows(rows: list[dict] | None) -> list[dict]:
    bank = rows if rows is not None else load_viral_bank()
    # One entry per distinct opening line (the bank repeats some);
    # keep the row with the most views so credit points at the
    # best-documented source.
    best: dict[str, dict] = {}
    for row in bank:
        hook = " ".join(str(row.get("hook") or "").split())
        if len(hook) < 8:
            continue
        key = hook.lower()
        views = row.get("view_count")
        views = views if isinstance(views, (int, float)) else -1
        current = best.get(key)
        current_views = (current.get("view_count")
                         if current and isinstance(current.get("view_count"), (int, float))
                         else -1)
        if current is None or views > current_views:
            best[key] = row
    return list(best.values())


def search_hooks(*, q: str = "", pattern: str = "", category: str = "",
                 format: str = "", platform: str = "", limit: int = 24,
                 offset: int = 0, rows: list[dict] | None = None) -> dict:
    """Search/filter bank hooks by text, pattern, category, format,
    platform. Facets describe the whole hook library, not the page."""
    library = _hook_rows(rows)
    bank_total = len(rows) if rows is not None else len(load_viral_bank())
    query = (q or "").strip().lower()
    terms = [t for t in re.split(r"\s+", query) if t]

    def matches(row: dict) -> bool:
        if pattern and classify_hook(str(row.get("hook") or "")) != pattern:
            return False
        for field, wanted in (("category", category), ("format", format),
                              ("platform", platform)):
            if wanted and str(row.get(field) or "").lower() != wanted.lower():
                return False
        if not terms:
            return True
        haystack = " ".join([
            str(row.get("hook") or ""), str(row.get("creator") or ""),
            str(row.get("title") or ""), str(row.get("category") or ""),
            str(row.get("format") or ""), str(row.get("why_it_worked") or ""),
            PATTERN_LABELS[classify_hook(str(row.get("hook") or ""))],
        ]).lower()
        return all(t in haystack for t in terms)

    found = [r for r in library if matches(r)]

    def rank(row: dict):
        hook = str(row.get("hook") or "").lower()
        exact = 0 if query and query in hook else 1
        views = row.get("view_count")
        return (exact, -(views if isinstance(views, (int, float)) else -1),
                hook)

    found.sort(key=rank)
    limit = max(1, min(int(limit), 60))
    offset = max(0, int(offset))
    facets = {
        "pattern": [{"value": key, "label": PATTERN_LABELS[key], "count": count}
                    for key, count in Counter(
                        classify_hook(str(r.get("hook") or ""))
                        for r in library).most_common()],
        **{
            field: [{"value": value, "count": count}
                    for value, count in Counter(
                        str(r.get(field) or "") for r in library if r.get(field)
                    ).most_common()]
            for field in ("category", "format", "platform")
        },
    }
    return {
        "total": len(found),
        "library_total": len(library),
        "bank_total": bank_total,
        "limit": limit,
        "offset": offset,
        "items": [hook_public(r) for r in found[offset:offset + limit]],
        "facets": facets,
        "note": (f"{len(library)} of {bank_total} viral-bank entries carry "
                 "an opening hook; only those are listed. Insert adds an "
                 "editable pattern template, never the creator's line."),
    }


def find_hook(entry_id: str, *, rows: list[dict] | None = None) -> dict | None:
    """Public hook for a bank entry id, or None if it has no hook."""
    row = find_viral_entry(entry_id, rows=rows)
    if row is None or len(" ".join(str(row.get("hook") or "").split())) < 8:
        return None
    return hook_public(row)


def _strip_existing_hook(current: str, target: str) -> tuple[str, bool]:
    """Remove a previously inserted hook so a new one replaces it.

    Wave 8 round 6: inserting a second, different-pattern hook used to
    stack two templates (caption), two ``HOOK:`` lines (script), or two
    ``Hook style:`` lines (instructions) — the author then had to delete
    one by hand and could publish both. One hook slot per text: known
    pattern templates at the top (caption), leading ``HOOK:`` blocks
    (script, even if the author edited the template), and ``Hook
    style:`` lines (instructions) are removed before inserting. Body
    text below the hook is preserved verbatim. Returns (rest, removed).
    """
    if target == "instructions":
        lines = current.splitlines()
        kept = [ln for ln in lines if not ln.strip().startswith("Hook style:")]
        return "\n".join(kept).strip(), len(kept) != len(lines)
    rest = current.strip()
    removed = False
    templates = sorted(PATTERN_TEMPLATES.values(), key=len, reverse=True)
    while rest:
        if target == "script" and rest.upper().startswith("HOOK:"):
            # Leading HOOK block runs to the first blank line; with no
            # blank line it is just the first line (never the script).
            _block, sep, tail = rest.partition("\n\n")
            if not sep:
                _line, _nl, tail = rest.partition("\n")
            rest, removed = tail.strip(), True
            continue
        matched = next((t for t in templates
                        if rest == t or rest.startswith(t + "\n")), None)
        if matched is None:
            break
        rest, removed = rest[len(matched):].strip(), True
    return rest, removed


def insert_hook(current_text: str, hook: dict, *, target: str = "caption") -> dict:
    """Insert a hook pattern into a caption/script/agent instructions.

    caption: template becomes the opening line. script: template is
    labelled ``HOOK:`` so the beat is obvious while filming.
    instructions (wizard): an instruction line carrying the template
    plus the source credit and a do-not-copy rule. Idempotent: if the
    template/instruction is already present, text is returned
    unchanged with ``inserted: False``. Inserting a *different* hook
    replaces the previously inserted one (``replaced: True``) instead
    of stacking two hooks.
    """
    if target not in ("caption", "script", "instructions"):
        raise ValueError("Hook target must be caption, script, or instructions.")
    current = str(current_text or "")
    template = hook["template"]
    if target == "instructions":
        addition = (
            f"Hook style: open posts with a {hook['pattern_label'].lower()} "
            f"pattern like \"{template}\" — fill the [brackets] in your own "
            f"words. Pattern inspired by {hook['credit']}; never copy the "
            "original line.")
        if addition in current and current.count("Hook style:") == 1:
            return {"text": current, "inserted": False, "replaced": False,
                    "target": target,
                    "credit": hook["credit"], "pattern": hook["pattern"]}
        rest, replaced = _strip_existing_hook(current, target)
        text = (rest + "\n" + addition).strip() if rest else addition
        return {"text": text, "inserted": True, "replaced": replaced,
                "target": target,
                "credit": hook["credit"], "pattern": hook["pattern"]}
    addition = f"HOOK: {template}" if target == "script" else template
    rest, replaced = _strip_existing_hook(current, target)
    if replaced and current.strip().startswith(addition) and rest == current.strip()[len(addition):].strip():
        # Same hook already in the slot (and no stacked extras below it
        # were stripped): unchanged.
        return {"text": current, "inserted": False, "replaced": False,
                "target": target,
                "credit": hook["credit"], "pattern": hook["pattern"]}
    text = f"{addition}\n\n{rest}" if rest else addition
    return {"text": text, "inserted": True, "replaced": replaced,
            "target": target,
            "credit": hook["credit"], "pattern": hook["pattern"]}
