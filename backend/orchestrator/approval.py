"""Human-approval gate setting (admin-toggleable, default AUTONOMOUS).

One default everywhere: ``DEFAULT_REQUIRE_HUMAN_APPROVAL = False``
(autonomous; the quality check still always applies). Per-agent
``preview_mode``/``require_human_approval`` guardrails default to the
same value when unset — previously the new-agent UI defaulted preview
ON while agent creation and the global flag defaulted OFF.

Resolution order for a run:
1. An explicit ``require_approval`` argument to ``run_cycle_v2``.
2. Per-agent override: ``agent.guardrails["require_human_approval"]``
   (or legacy ``preview_mode``) when present.
3. Global flag: the ``app_settings`` DB row set via
   POST /orchestrator/settings, falling back to the legacy local JSON
   file (pre-DB installs), then the ``REQUIRE_HUMAN_APPROVAL`` env var.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from config.settings import settings

logger = logging.getLogger(__name__)

DEFAULT_REQUIRE_HUMAN_APPROVAL = False
_SETTING_KEY = "require_human_approval"


def _settings_file() -> Path:
    return Path(settings.media_local_dir) / "orchestrator_settings.json"


def _db_value() -> bool | None:
    try:
        from backend.db.session import SessionLocal
        from backend.models.app_setting import AppSetting

        with SessionLocal() as db:
            row = db.get(AppSetting, _SETTING_KEY)
            if row is not None:
                return row.value.strip().lower() in {"true", "1", "yes"}
    except Exception as exc:  # DB not migrated yet / unavailable
        logger.warning("Approval flag DB read failed (%s); using fallback", type(exc).__name__)
    return None


def get_global_require_human_approval() -> bool:
    """Global flag: DB row wins, legacy file next, env/default last."""
    value = _db_value()
    if value is not None:
        return value
    try:
        data = json.loads(_settings_file().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("require_human_approval"), bool):
            return bool(data["require_human_approval"])
    except (FileNotFoundError, ValueError, OSError):
        pass
    return bool(getattr(settings, "require_human_approval", DEFAULT_REQUIRE_HUMAN_APPROVAL))


def set_global_require_human_approval(value: bool) -> bool:
    """Persist the global flag in the DB (survives redeploys/workers)."""
    from backend.db.session import SessionLocal
    from backend.models.app_setting import AppSetting

    with SessionLocal() as db:
        row = db.get(AppSetting, _SETTING_KEY)
        if row is None:
            db.add(AppSetting(key=_SETTING_KEY, value="true" if value else "false"))
        else:
            row.value = "true" if value else "false"
        db.commit()
    return bool(value)


def effective_require_human_approval(agent_guardrails: dict | None = None) -> bool:
    """Per-agent guardrails override wins; otherwise the global flag applies."""
    guardrails = agent_guardrails or {}
    for key in ("require_human_approval", "preview_mode"):
        override = guardrails.get(key)
        if isinstance(override, bool):
            return override
    return get_global_require_human_approval()
