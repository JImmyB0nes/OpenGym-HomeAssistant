from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.device_automation import (
    DEVICE_TRIGGER_BASE_SCHEMA,
    InvalidDeviceAutomationConfig,
)
from homeassistant.const import CONF_DEVICE_ID, CONF_DOMAIN, CONF_PLATFORM, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, HassJob, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN

TRIGGER_TYPES: dict[str, str] = {
    "workout_finished": "opengym_workout_finished",
    "personal_record": "opengym_personal_record",
    "weighin_logged": "opengym_weighin_logged",
}

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_TYPE): vol.In(list(TRIGGER_TYPES)),
        vol.Optional("test"): cv.boolean,
    }
)


def _entry_from_device(hass: HomeAssistant, device_id: str):
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    for domain, identifier in device.identifiers:
        if domain == DOMAIN:
            for entry in hass.config_entries.async_entries(DOMAIN):
                if entry.entry_id == identifier:
                    return entry
    return None


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, Any]]:
    if _entry_from_device(hass, device_id) is None:
        return []
    return [
        {
            CONF_PLATFORM: "device",
            CONF_DOMAIN: DOMAIN,
            CONF_DEVICE_ID: device_id,
            CONF_TYPE: trigger_type,
        }
        for trigger_type in TRIGGER_TYPES
    ]


async def async_get_trigger_capabilities(
    hass: HomeAssistant, config: ConfigType
) -> dict[str, vol.Schema]:
    return {
        "extra_fields": vol.Schema(
            {vol.Optional("test", default=False): cv.boolean}
        )
    }


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    event_name = TRIGGER_TYPES[config[CONF_TYPE]]
    entry = _entry_from_device(hass, config[CONF_DEVICE_ID])
    if entry is None:
        raise InvalidDeviceAutomationConfig(
            f"device {config[CONF_DEVICE_ID]} is not an openGym profile"
        )
    only_real = not config.get("test", False)
    job = HassJob(action)

    @callback
    def _handle(event) -> None:
        if event.data.get("entry_id") != entry.entry_id:
            return
        if only_real and event.data.get("test"):
            return
        hass.async_run_hass_job(
            job,
            {
                "trigger": {
                    "platform": "device",
                    "domain": DOMAIN,
                    "device_id": config[CONF_DEVICE_ID],
                    "type": config[CONF_TYPE],
                    "description": event_name,
                    "message": event.data,
                }
            },
            event.context,
        )

    return hass.bus.async_listen(event_name, _handle)
