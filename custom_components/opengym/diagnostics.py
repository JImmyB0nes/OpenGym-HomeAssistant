from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import OpenGymError
from .const import CONF_SECRET, CONF_TOKEN, CONF_URL, CONF_WEBHOOK_ID


def _mask(value: str | None) -> str | None:
    return f"…{value[-4:]}" if value else value


def _scrub(value: Any, secrets: list[str]) -> Any:
    if isinstance(value, str):
        for secret in secrets:
            if secret and secret in value:
                value = value.replace(secret, _mask(secret) or "")
        return value
    if isinstance(value, dict):
        return {k: _scrub(v, secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v, secrets) for v in value]
    return value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    runtime = getattr(entry, "runtime_data", None)
    coordinator = getattr(runtime, "coordinator", None) if runtime else None
    state = coordinator.data if coordinator else None

    data = dict(entry.data)
    for key in (CONF_TOKEN, CONF_SECRET):
        if data.get(key):
            data[key] = "**redacted**"
    data[CONF_WEBHOOK_ID] = _mask(data.get(CONF_WEBHOOK_ID))

    diag: dict[str, Any] = {
        "config_entry": {
            "url": data.get(CONF_URL),
            "webhook_id": data.get(CONF_WEBHOOK_ID),
            "title": entry.title,
            "options": dict(entry.options),
            "data": data,
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success
            if coordinator
            else None,
            "last_exception": repr(coordinator.last_exception)
            if coordinator and coordinator.last_exception
            else None,
            "consecutive_failures": getattr(coordinator, "consecutive_failures", None),
            "is_admin": getattr(coordinator, "is_admin", None),
            "has_presence": getattr(coordinator, "presence", None) is not None,
            "rev": getattr(coordinator, "rev", None),
            "rev_fast_path": getattr(coordinator, "rev_supported", None),
            "full_fetches": getattr(coordinator, "full_fetches", None),
            "rev_skips": getattr(coordinator, "rev_skips", None),
        },
        "features": {
            "nudge_check": getattr(coordinator, "nudge_supported", None),
            "coach": getattr(coordinator, "coach_enabled", None),
            "watch": getattr(coordinator, "watch_supported", None),
            "watches_paired": len(getattr(coordinator, "watch_links", None) or []),
            "integrations": getattr(coordinator, "integrations_enabled", None),
            "cohort": (getattr(coordinator, "cohort", None) or {}).get("ok"),
            "trainer": getattr(coordinator, "trainer_supported", None),
            "trainer_members": len(getattr(coordinator, "members", None) or []),
            "session_trackable": getattr(coordinator, "session_trackable", None),
            "training_now": getattr(coordinator, "session", None) is not None,
            "coach_jobs_open": len(getattr(coordinator, "coach_jobs", None) or {}),
            "coach_auto_debrief": getattr(coordinator, "coach_auto_debrief", None),
            "weekly_goal_set_in_ha": bool(getattr(coordinator, "weekly_goal_override", None)),
        },
    }

    if coordinator is not None and getattr(coordinator, "integrations_enabled", None):
        conns = []
        for conn in getattr(coordinator, "connections", None) or []:
            item = {
                k: conn.get(k)
                for k in (
                    "id", "label", "status", "paused", "events", "failures",
                    "queued", "failed", "lastOk", "lastError", "createdAt",
                )
            }
            item["url"] = (conn.get("info") or {}).get("url")
            try:
                log = await coordinator.client.integration_log(str(conn.get("id")))
                item["log"] = (log.get("log") or [])[:50]
            except OpenGymError as err:
                item["log_error"] = str(err)
            conns.append(item)
        diag["integrations"] = conns

    if state is not None:
        diag["state"] = {
            "unit": state.unit,
            "workouts": len(state.workouts),
            "weigh_ins": len(state.bodyweight),
            "routines": len(state.routines),
            "custom_exercises": state.custom_ex_count(),
            "last_workout": state.workouts[-1].get("d") if state.workouts else None,
        }

    secrets = [
        str(v) for v in (entry.data.get(CONF_WEBHOOK_ID), entry.data.get(CONF_TOKEN), entry.data.get(CONF_SECRET))
        if isinstance(v, str) and len(v) >= 8
    ]
    return _scrub(diag, secrets)
