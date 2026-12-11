"""Human-approval gate setting (Phase 1, admin-toggleable, default AUTONOMOUS).

Resolution order for a run:
1. An explicit ``require_approval`` argument to ``run_cycle_v2`` (tests / one-off runs).
2. Per-agent override: ``agent.guardrails["require_human_approval"]`` (bool, when present).
3. Global flag: the runtime value set via POST /orchestrator/settings
   (persisted to ``<media_local_dir>/orchestrator_settings.json``), falling
   back to the ``REQUIRE_HUMAN_APPROVAL`` env var (``settings.require_human_approval``).

The self-judge gate is NOT toggleable — a failing draft never publishes in
either mode. Only the human step is toggleable.
"""
from __future__ import annotations

import json
from pathlib import Path

from config.settings import settings


def _settings_file() -> Path:
    return Path(settings.media_local_dir) / "orchestrator_settings.json"


def get_global_require_human_approval() -> bool:
    """Global flag: runtime override file wins, env var is the default."""
    try:
        data = json.loads(_settings_file().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("require_human_approval"), bool):
            return bool(data["require_human_approval"])
    except (FileNotFoundError, ValueError, OSError):
        pass
    return bool(settings.require_human_approval)


def set_global_require_human_approval(value: bool) -> bool:
    """Persist the global flag (survives restarts). Returns the stored value."""
    path = _settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"require_human_approval": bool(value)}, indent=2), encoding="utf-8"
    )
    return bool(value)


def effective_require_human_approval(agent_guardrails: dict | None = None) -> bool:
    """Per-agent guardrails override wins; otherwise the global flag applies."""
    guardrails = agent_guardrails or {}
    override = guardrails.get("require_human_approval")
    if isinstance(override, bool):
        return override
    return get_global_require_human_approval()
