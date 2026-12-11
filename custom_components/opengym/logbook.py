"""Describe openGym events in the Home Assistant logbook.

Every signed webhook delivery (workout finished, new personal record,
weigh-in) shows up as a readable line, e.g. "openGym finished Push
(12,400 kg volume, 18 sets, 54 min)", without any automation.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback

from . import logic
from .const import (
    DOMAIN,
    EVENT_COACH_ANSWER,
    EVENT_COACH_DEBRIEF,
    EVENT_TYPES,
    EVENT_WORKOUT_ENDED,
    EVENT_WORKOUT_STARTED,
)

LOGBOOK_ICONS = {
    "workout.finished": "mdi:weight-lifter",
    "workout.pr": "mdi:trophy",
    "weighin.logged": "mdi:scale-bathroom",
}


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, Any]]], None],
) -> None:
    """Register a describer for each openGym bus event."""

    def _entry_title(entry_id: str | None) -> str:
        entry = hass.config_entries.async_get_entry(entry_id) if entry_id else None
        return (entry.title if entry else None) or "openGym"

    for og_type, bus_event in EVENT_TYPES.items():

        @callback
        def _describe(event: Event, og_type: str = og_type) -> dict[str, Any]:
            data = dict(event.data)
            return {
                "name": _entry_title(data.get("entry_id")),
                "message": logic.logbook_message(og_type, data, hass.config.language),
                "icon": LOGBOOK_ICONS.get(og_type, "mdi:dumbbell"),
            }

        async_describe_event(DOMAIN, bus_event, _describe)

    for kind, bus_event in (("ask", EVENT_COACH_ANSWER), ("debrief", EVENT_COACH_DEBRIEF)):

        @callback
        def _describe_coach(event: Event, kind: str = kind) -> dict[str, Any]:
            data = dict(event.data)
            return {
                "name": _entry_title(data.get("entry_id")),
                "message": logic.coach_logbook_message(kind, data, hass.config.language),
                "icon": "mdi:account-tie-voice",
            }

        async_describe_event(DOMAIN, bus_event, _describe_coach)

    for started, bus_event in ((True, EVENT_WORKOUT_STARTED), (False, EVENT_WORKOUT_ENDED)):

        @callback
        def _describe_session(event: Event, started: bool = started) -> dict[str, Any]:
            data = dict(event.data)
            return {
                "name": _entry_title(data.get("entry_id")),
                "message": logic.session_logbook_message(started, data, hass.config.language),
                "icon": "mdi:weight-lifter" if started else "mdi:flag-checkered",
            }

        async_describe_event(DOMAIN, bus_event, _describe_session)
