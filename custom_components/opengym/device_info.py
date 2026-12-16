from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_URL, DOMAIN


def open_gym_device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title or "openGym",
        manufacturer="openGym",
        model="Self-hosted instance",
        configuration_url=entry.data.get(CONF_URL),
    )


def prune_entities(hass, entry: ConfigEntry, platform: str, keys) -> None:
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    for key in keys:
        entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
        if entity_id:
            registry.async_remove(entity_id)


def _english_names() -> dict[str, dict[str, str]]:
    import json
    from pathlib import Path

    try:
        data = json.loads((Path(__file__).parent / "translations" / "en.json").read_text("utf-8"))
    except (OSError, ValueError):  # pragma: no cover
        return {}
    return {
        platform: {key: str(v.get("name") or key) for key, v in keys.items() if isinstance(v, dict)}
        for platform, keys in (data.get("entity") or {}).items()
    }


_EN_NAMES = _english_names()


def suggested_entity_id(entry: ConfigEntry, platform: str, key: str | None) -> str:
    from homeassistant.util import slugify

    name = _EN_NAMES.get(platform, {}).get(key or "", key or "")
    device = entry.title or "openGym"
    return f"{platform}.{slugify(device + ' ' + name)}"


def member_device_info(entry: ConfigEntry, member_id: str, name: str | None) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}_member_{member_id}")},
        name=name or f"Member {member_id}",
        manufacturer="openGym",
        model="Member (trainer view)",
        via_device=(DOMAIN, entry.entry_id),
    )


def suggested_member_entity_id(entry: ConfigEntry, platform: str, member_name: str | None, key: str) -> str:
    from homeassistant.util import slugify

    name = _EN_NAMES.get(platform, {}).get(key, key)
    return f"{platform}.{slugify((entry.title or 'openGym') + ' ' + (member_name or 'member') + ' ' + name)}"
