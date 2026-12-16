from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .state import OpenGymState

_LOGGER = logging.getLogger(__name__)

TOP_EXERCISES = 8


def statistic_prefix(entry_id: str) -> str:
    return f"{DOMAIN}:{re.sub(r'[^a-z0-9_]', '_', entry_id.lower())}"


def _slug(value: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]", "_", str(value).lower())).strip("_") or "x"


def _start(day: date) -> datetime:
    return dt_util.start_of_local_day(day)


def build_statistics(state: OpenGymState, entry_id: str, title: str = "openGym") -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    prefix = statistic_prefix(entry_id)
    unit = "lb" if state.unit == "lb" else "kg"
    out: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []

    weights = state.daily_weights()
    if weights:
        out.append((
            _meta(f"{prefix}_body_weight", f"{title} body weight", unit, mean=True),
            [{"start": _start(d), "mean": w, "min": w, "max": w, "state": w} for d, w in weights],
        ))

    volume = state.daily_volume()
    if volume:
        total = 0.0
        rows = []
        for d, v in volume:
            total += v
            rows.append({"start": _start(d), "state": round(v, 1), "sum": round(total, 1)})
        out.append((_meta(f"{prefix}_volume", f"{title} volume", unit, mean=False), rows))

    for ex_id in state.top_exercises(TOP_EXERCISES):
        series = state.exercise_1rm_series(ex_id)
        if not series:
            continue
        name = state.exercise_name(ex_id, state.lang)
        out.append((
            _meta(f"{prefix}_1rm_{_slug(ex_id)}", f"{title} 1RM {name}", unit, mean=True),
            [{"start": _start(d), "mean": v, "min": v, "max": v, "state": v} for d, v in series],
        ))
    return out


def _meta(statistic_id: str, name: str, unit: str, *, mean: bool) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "source": DOMAIN,
        "statistic_id": statistic_id,
        "name": name,
        "unit_of_measurement": unit,
        "has_sum": not mean,
        "has_mean": mean,
    }
    try:
        from homeassistant.components.recorder.models import (
            StatisticMeanType,
            StatisticMetaData,
        )
    except ImportError:  # pragma: no cover
        return meta
    meta.pop("has_mean")
    meta["mean_type"] = StatisticMeanType.ARITHMETIC if mean else StatisticMeanType.NONE
    if "unit_class" in getattr(StatisticMetaData, "__annotations__", {}):
        meta["unit_class"] = "mass"
    return meta


async def async_import_statistics(
    hass: HomeAssistant,
    entry_id: str,
    title: str,
    state: OpenGymState,
    previous_ids: set[str] | None = None,
) -> set[str]:
    if "recorder" not in hass.config.components:
        return set()
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import async_add_external_statistics

    series = build_statistics(state, entry_id, title)
    ids = {meta["statistic_id"] for meta, _ in series}
    stale = sorted(ids | (previous_ids or set()))
    if stale:
        try:
            get_instance(hass).async_clear_statistics(stale)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("openGym: could not clear statistics (%s)", err)
    for meta, rows in series:
        try:
            async_add_external_statistics(hass, meta, rows)  # type: ignore[arg-type]
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("openGym: could not import statistics %s (%s)", meta["statistic_id"], err)
    _LOGGER.debug("openGym: imported %d statistics series", len(series))
    return ids
