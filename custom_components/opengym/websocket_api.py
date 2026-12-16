from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, INTEGRATION_VERSION, MAP_SLUGS

_LOGGER = logging.getLogger(__name__)

ERR_NOT_READY = "not_ready"


@callback
def async_setup_ws(hass: HomeAssistant) -> None:
    if hass.data.get(f"{DOMAIN}_ws_registered"):
        return
    websocket_api.async_register_command(hass, ws_detail)
    websocket_api.async_register_command(hass, ws_version)
    websocket_api.async_register_command(hass, ws_progress)
    hass.data[f"{DOMAIN}_ws_registered"] = True


@websocket_api.websocket_command(
    {
        vol.Required("type"): "opengym:detail",
        vol.Required("muscle"): str,
        vol.Optional("entry_id"): str,
        vol.Optional("entity_id"): str,
    }
)
@callback
def ws_detail(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    from .coordinator import OpenGymDataCoordinator

    entry = _resolve_entry(hass, msg.get("entry_id"), msg.get("entity_id"))
    if entry is None or getattr(entry, "runtime_data", None) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no openGym entry")
        return
    coordinator: OpenGymDataCoordinator | None = getattr(
        entry.runtime_data, "coordinator", None
    )
    state = coordinator.data if coordinator else None
    if state is None:
        connection.send_error(msg["id"], ERR_NOT_READY, "openGym data not ready")
        return
    muscle = msg.get("muscle")
    if muscle not in MAP_SLUGS:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "unknown muscle")
        return
    connection.send_result(msg["id"], state.muscle_detail(muscle, dt_util.now().date()))


def _resolve_entry(hass: HomeAssistant, entry_id: str | None, entity_id: str | None):
    if not entry_id and entity_id:
        from homeassistant.helpers import entity_registry as er

        reg_entry = er.async_get(hass).async_get(entity_id)
        entry_id = reg_entry.config_entry_id if reg_entry else None
    if entry_id:
        entry = hass.config_entries.async_get_entry(entry_id)
        return entry if entry is not None and entry.domain == DOMAIN else None
    return next(
        (
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if getattr(e, "runtime_data", None) is not None
        ),
        None,
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "opengym:progress",
        vol.Optional("entry_id"): str,
        vol.Optional("entity_id"): str,
        vol.Optional("days", default=365): vol.All(int, vol.Range(min=7, max=3650)),
        vol.Optional("exercises", default=8): vol.All(int, vol.Range(min=1, max=20)),
    }
)
@callback
def ws_progress(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    entry = _resolve_entry(hass, msg.get("entry_id"), msg.get("entity_id"))
    coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
    if entry is None or coordinator is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no openGym entry")
        return
    if coordinator.data is None:
        connection.send_error(msg["id"], ERR_NOT_READY, "openGym data not ready")
        return
    result = coordinator.data.progress(dt_util.now().date(), msg["days"], msg["exercises"])
    result["entry_id"] = entry.entry_id
    result["version"] = INTEGRATION_VERSION
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({"type": "opengym:version"})
@callback
def ws_version(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    connection.send_result(msg["id"], {"version": INTEGRATION_VERSION})
