"""0.13: comparison, trainer view, goals, weekly report, gym presence, LLM tools."""
from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, intent, llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from test_features_012 import _ids
from test_smoke import H, URL, _calls, _entry, _mock_all, _setup


def _accept_puts(aioclient_mock) -> None:
    async def put_effect(method, url, data):
        return AiohttpClientMockResponse(method, url, headers=H, json={"ok": True, "ts": 1, "rev": 8, "wid": None})

    aioclient_mock.put(f"{URL}/api/data", side_effect=put_effect)


async def _say(hass, name, slots=None, language="de"):
    slots = {k: {"value": v} for k, v in (slots or {}).items()}
    return (await intent.async_handle(hass, "test", name, slots, language=language)).speech["plain"]["speech"]


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_comparison(hass: HomeAssistant, aioclient_mock) -> None:
    assert await async_setup_component(hass, "intent", {})
    entry = await _setup(hass, aioclient_mock)
    st = hass.states.get("sensor.opengym_comparison")
    assert st.state == "63"
    assert st.attributes["sessions_per_week"] == 3.2 and st.attributes["sessions_per_week_median"] == 2.5
    assert st.attributes["people"] == 12 and st.attributes["exercises"][0]["name"] == "Bench Press"
    assert (await _say(hass, "OpenGymCompare")).startswith("Du bist stärker als 63 % der Vergleichsgruppe.")
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_no_comparison_without_coach(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock, coach=False)
    assert "comparison" not in _ids(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_trainer_view(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock, trainer=True)
    assert hass.states.get("sensor.opengym_lena_last_workout").state == "2026-12-01"
    assert hass.states.get("sensor.opengym_lena_days_without_workout").state == "10"
    assert hass.states.get("sensor.opengym_lena_week_streak").state == "4"
    week = hass.states.get("sensor.opengym_lena_workouts_this_week")
    assert week.state == "1" and week.attributes["planned"] == 3
    assert hass.states.get("sensor.opengym_lena_body_weight").state == "64.2"
    inactive = hass.states.get("binary_sensor.opengym_lena_inactive")
    assert inactive.state == "on" and inactive.attributes["missed_days"] == 2
    device = dr.async_get(hass).async_get_device(identifiers={("opengym", f"{entry.entry_id}_member_m1")})
    assert device and device.name == "Lena" and device.via_device_id
    # the connection ends: the member's entities become unavailable
    coordinator = entry.runtime_data.coordinator
    coordinator.members = []
    coordinator.async_update_listeners()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.opengym_lena_last_workout").state == "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_not_a_trainer_asks_only_once(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.trainer_supported is False
    n = len(_calls(aioclient_mock, "GET", "/api/trainer/members"))
    await coordinator._async_update_extras()
    assert len(_calls(aioclient_mock, "GET", "/api/trainer/members")) == n
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_goals(hass: HomeAssistant, aioclient_mock) -> None:
    assert await async_setup_component(hass, "intent", {})
    entry = await _setup(hass, aioclient_mock)
    _accept_puts(aioclient_mock)
    # goal weight: written to openGym's targetW; 0 clears it; nonsense is refused
    assert hass.states.get("number.opengym_goal_weight").state == "78.0"
    await hass.services.async_call("number", "set_value", {"entity_id": "number.opengym_goal_weight", "value": 77.5}, blocking=True)
    assert [c for c in aioclient_mock.mock_calls if c[0] == "PUT"][-1][2]["state"]["targetW"] == 77.5
    await hass.services.async_call("number", "set_value", {"entity_id": "number.opengym_goal_weight", "value": 0}, blocking=True)
    assert [c for c in aioclient_mock.mock_calls if c[0] == "PUT"][-1][2]["state"]["targetW"] is None
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("number", "set_value", {"entity_id": "number.opengym_goal_weight", "value": 5}, blocking=True)
    # weekly goal: follows the plan (push + pull = 2), until set in HA
    goal = hass.states.get("number.opengym_weekly_workout_goal")
    assert goal.state == "2.0" and goal.attributes["source"] == "plan"
    progress = hass.states.get("sensor.opengym_weekly_goal")
    assert progress.attributes["goal"] == 2
    await hass.services.async_call("number", "set_value", {"entity_id": "number.opengym_weekly_workout_goal", "value": 4}, blocking=True)
    progress = hass.states.get("sensor.opengym_weekly_goal")
    done = progress.attributes["done"]
    assert progress.attributes["goal"] == 4 and progress.state == str(round(100 * done / 4))
    assert hass.states.get("number.opengym_weekly_workout_goal").attributes["source"] == "home_assistant"
    assert (await _say(hass, "OpenGymWeeklyGoal")).endswith(("Trainings.", "diese Woche."))
    await hass.services.async_call("number", "set_value", {"entity_id": "number.opengym_weekly_workout_goal", "value": 0}, blocking=True)
    assert hass.states.get("sensor.opengym_weekly_goal").attributes["goal"] == 2
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_weekly_report(hass: HomeAssistant, aioclient_mock) -> None:
    assert await async_setup_component(hass, "intent", {})
    entry = await _setup(hass, aioclient_mock)
    res = await hass.services.async_call("opengym", "get_weekly_report", {"lang": "de"}, blocking=True, return_response=True)
    assert res["week_offset"] == 0 and res["planned"] == 2 and res["text"].startswith("Diese Woche")
    last = await hass.services.async_call("opengym", "get_weekly_report", {"week_offset": -1, "lang": "en"},
                                          blocking=True, return_response=True)
    assert last["text"].startswith("Last week")
    assert (await _say(hass, "OpenGymWeeklyReport", {"which": "last"})).startswith("Letzte Woche")
    assert (await _say(hass, "OpenGymWeeklyReport")).startswith("Diese Woche")
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_gym_presence(hass: HomeAssistant, aioclient_mock) -> None:
    live = {"on": True}
    row = {"id": "u1", "live": {"name": "Push", "exIdx": 0, "exTotal": 4, "setsDone": 1, "setsTotal": 12,
                                "startedAt": 1_700_000_000_000, "updatedAt": 1_700_000_060_000}}

    async def users(method, url, data):
        return AiohttpClientMockResponse(method, url, headers=H, json={"users": [row if live["on"] else {"id": "u1"}]})

    aioclient_mock.get(f"{URL}/api/admin/users", side_effect=users)
    _mock_all(aioclient_mock)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    events = []
    hass.bus.async_listen("opengym_workout_started", events.append)
    hass.bus.async_listen("opengym_workout_ended", events.append)
    coordinator = entry.runtime_data.coordinator
    # already training at start-up: state yes, but no "started" event
    assert hass.states.get("binary_sensor.opengym_training_now").state == "on"
    assert int(hass.states.get("sensor.opengym_workout_duration").state) > 0
    assert not events
    live["on"] = False
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.opengym_training_now").state == "off"
    assert events[-1].event_type == "opengym_workout_ended" and events[-1].data["name"] == "Push"
    assert events[-1].data["duration_min"] > 0
    live["on"] = True
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    assert events[-1].event_type == "opengym_workout_started"
    session = hass.states.get("event.opengym_workout_session")
    assert session.attributes["event_type"] == "started" and session.attributes["source"] == "presence"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_no_presence_entities_without_admin_or_watch(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock, admin=False, links=False)
    keys = _ids(hass, entry)
    for key in ("training_now", "workout_duration", "workout_session"):
        assert key not in keys, key
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_llm_tools(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    ctx = llm.LLMContext(platform="test", context=None, language="de", assistant="conversation", device_id=None)
    api = await llm.async_get_api(hass, "opengym", ctx)
    names = {t.name for t in api.tools}
    assert names == {"opengym_overview", "opengym_workout_history", "opengym_exercise_progress",
                     "opengym_muscle_status", "opengym_body_weight", "opengym_weekly_report"}

    async def call(name, **args):
        return await api.async_call_tool(llm.ToolInput(tool_name=name, tool_args=args))

    overview = await call("opengym_overview")
    assert overview["this_week"]["planned"] == 2 and overview["body_weight"]["goal"] == 78
    assert overview["next_workout"]["name"] in ("Push", "Pull")
    history = await call("opengym_workout_history", days=30)
    assert history["count"] >= 1 and history["workouts"][0]["exercises"][0]["best_set"] == "80 kg x 8"
    bench = await call("opengym_exercise_progress", exercise="bench")
    assert bench["exercise"] == "Barbell Bench Press" and bench["latest"] == pytest.approx(101.3, abs=0.1)
    assert "trained_exercises" in await call("opengym_exercise_progress", exercise="Zumba")
    muscles = await call("opengym_muscle_status")
    assert {m["muscle"] for m in muscles["muscles"]} >= {"chest", "upper back"}
    weight = await call("opengym_body_weight", days=30)
    assert [r["weight"] for r in weight["readings"]] == [81.0, 80.2] and weight["change"] == -0.8
    report = await call("opengym_weekly_report", week_offset=-1)
    assert report["week_offset"] == -1
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_new_sentences_end_to_end(hass: HomeAssistant, aioclient_mock) -> None:
    pytest.importorskip("hassil")
    pytest.importorskip("home_assistant_intents")
    from homeassistant.components import conversation
    from homeassistant.core import Context

    entry = await _setup(hass, aioclient_mock)
    await hass.async_block_till_done()
    for component in ("homeassistant", "conversation", "intent"):
        assert await async_setup_component(hass, component, {})

    async def say(text, lang):
        result = await conversation.async_converse(hass, text, None, Context(), language=lang)
        return result.response.speech["plain"]["speech"]

    assert (await say("Wie stehe ich im Vergleich?", "de")).startswith("Du bist stärker")
    assert (await say("how do I compare to the others", "en")).startswith("You are stronger")
    assert (await say("Wie war meine letzte Woche?", "de")).startswith("Letzte Woche")
    assert (await say("Wie war meine Woche?", "de")).startswith("Diese Woche")
    assert (await say("how was last week", "en")).startswith("Last week")
    assert "Training" in await say("Wie viele Trainings fehlen mir noch?", "de")
    assert "workout" in await say("did I reach my weekly goal", "en")
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_session_without_fast_tick_and_pruning(hass: HomeAssistant, aioclient_mock) -> None:
    """Regular refreshes alone keep the session current; losing admin removes the entities."""
    from homeassistant.helpers import entity_registry as er

    live = {"on": True, "admin": True}

    async def users(method, url, data):
        if not live["admin"]:
            return AiohttpClientMockResponse(method, url, status=403, headers=H, json={"error": "admin only"})
        row = {"id": "u1", **({"live": {"name": "Push", "startedAt": 1_700_000_000_000}} if live["on"] else {})}
        return AiohttpClientMockResponse(method, url, headers=H, json={"users": [row]})

    aioclient_mock.get(f"{URL}/api/admin/users", side_effect=users)
    _mock_all(aioclient_mock, links=False)
    entry = _entry()  # rev_interval 0: no fast tick at all
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.coordinator
    assert coordinator._unsub_fast is None
    assert hass.states.get("binary_sensor.opengym_training_now").state == "on"
    live["on"] = False
    await coordinator.async_refresh()  # same revision: the fast path
    await hass.async_block_till_done()
    assert coordinator.rev_skips >= 1
    assert hass.states.get("binary_sensor.opengym_training_now").state == "off"
    # admin rights gone, no watch: the session entities are removed on reload
    live["admin"] = False
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    keys = {e.translation_key for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    for key in ("training_now", "workout_duration", "workout_session"):
        assert key not in keys, key
    assert await hass.config_entries.async_unload(entry.entry_id)
