"""0.13.1: audit follow-ups — weekly goal across restarts, KI muscle tool, names, session availability."""
from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import llm
from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data

from test_smoke import _setup

GOAL = "number.opengym_weekly_workout_goal"


def _number_extra(value: float) -> dict:
    return {"native_value": value, "native_min_value": 0, "native_max_value": 14,
            "native_step": 1, "native_unit_of_measurement": None}


@pytest.mark.parametrize("expected_lingering_timers", [True])
@pytest.mark.parametrize(("source", "stored", "expected"), [
    ("home_assistant", 4.0, "4.0"),  # a goal set in HA survives a restart
    ("plan", 3.0, "2.0"),            # "follow the plan" (0) stays the plan: push + pull = 2
])
async def test_weekly_goal_after_restart(hass: HomeAssistant, aioclient_mock, source, stored, expected) -> None:
    mock_restore_cache_with_extra_data(hass, [(State(GOAL, str(stored), {"source": source}), _number_extra(stored))])
    entry = await _setup(hass, aioclient_mock)
    st = hass.states.get(GOAL)
    assert st.state == expected and st.attributes["source"] == source
    assert await hass.config_entries.async_unload(entry.entry_id)


async def _tools(hass, language="de"):
    ctx = llm.LLMContext(platform="test", context=None, language=language, assistant="conversation", device_id=None)
    api = await llm.async_get_api(hass, "opengym", ctx)

    async def call(name, **args):
        return await api.async_call_tool(llm.ToolInput(tool_name=name, tool_args=args))

    return call


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_muscle_tool_rows_and_overrides(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    state = entry.runtime_data.coordinator.data
    state.raw["muscleTargets"] = {"chest": [12, 22]}  # user override in openGym
    call = await _tools(hass)
    rows = {r["muscle"]: r for r in (await call("opengym_muscle_status"))["muscles"]}
    assert rows["chest"]["weekly_target"] == [12, 22]
    assert "forearm" in rows and rows["forearm"]["weekly_target"] is None
    week = state.week_sets(__import__("homeassistant.util.dt", fromlist=["now"]).now().date())
    assert round(sum(r["sets_this_week"] for r in rows.values()), 1) == round(
        sum(v for k, v in week.items() if k in {"trapezius", "deltoids", "chest", "upper-back", "serratus", "biceps",
                                                "triceps", "forearm", "abs", "obliques", "lower-back", "gluteal",
                                                "quadriceps", "hamstring", "adductors", "hip-flexors", "calves",
                                                "tibialis"}), 1)
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_exercise_tool_speaks_the_ha_language(hass: HomeAssistant, aioclient_mock) -> None:
    await hass.config.async_update(language="de")
    entry = await _setup(hass, aioclient_mock)
    entry.runtime_data.coordinator.data.lang = "de"
    call = await _tools(hass)
    hit = await call("opengym_exercise_progress", exercise="Bankdrücken")
    assert hit["exercise"] == "Bankdrücken mit Langhantel"
    miss = await call("opengym_exercise_progress", exercise="Zumba")
    assert miss["trained_exercises"] == ["Bankdrücken mit Langhantel"]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_session_entities_unavailable_once_untrackable(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock, links=False)
    coordinator = entry.runtime_data.coordinator
    assert hass.states.get("binary_sensor.opengym_training_now").state != "unavailable"
    coordinator.is_admin = False  # admin rights withdrawn while running
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.opengym_training_now").state == "unavailable"
    assert hass.states.get("sensor.opengym_workout_duration").state == "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_card_data_not_recorded(recorder_mock, hass: HomeAssistant, aioclient_mock) -> None:
    """0.13.2: kilobytes of card data stay out of the history database."""
    from homeassistant.components.recorder.history import get_significant_states
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

    start = dt_util.utcnow()
    entry = await _setup(hass, aioclient_mock)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    live = hass.states.get("sensor.opengym_muscle_balance").attributes
    assert "day_view" in live and "history" in live  # the cards still get everything
    hist = await recorder_mock.async_add_executor_job(
        get_significant_states, hass, start, None, ["sensor.opengym_muscle_balance"])
    recorded = hist["sensor.opengym_muscle_balance"][-1].attributes
    assert "day_view" not in recorded and "history" not in recorded and "trends" not in recorded
    assert "week_start" in recorded  # small attributes are kept
    assert await hass.config_entries.async_unload(entry.entry_id)
