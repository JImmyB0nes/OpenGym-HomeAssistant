"""0.13.2: findings of the full code review, end to end in Home Assistant."""
from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import intent
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from test_smoke import H, TODAY, URL, _calls, _entry, _mock_all, _setup, _state


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_calendar_short_windows(hass: HomeAssistant, aioclient_mock) -> None:
    """The calendar trigger asks for 15-minute windows inside one day."""
    entry = await _setup(hass, aioclient_mock)
    plan = hass.data["calendar"].get_entity("calendar.opengym_training_plan")
    day = dt_util.start_of_local_day(TODAY)
    events = await plan.async_get_events(hass, day, day + timedelta(minutes=15))
    assert [e.summary for e in events] == ["💪 Push"] or [e.summary for e in events] == ["Push"]
    noon = day + timedelta(hours=12)
    assert len(await plan.async_get_events(hass, noon, noon + timedelta(minutes=15))) == 1
    history = hass.data["calendar"].get_entity("calendar.opengym_workout_history")
    monday = dt_util.start_of_local_day(TODAY - timedelta(days=TODAY.weekday()))
    assert len(await history.async_get_events(hass, monday + timedelta(hours=10), monday + timedelta(hours=10, minutes=15))) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_statistics_forget_deleted_days(recorder_mock, hass: HomeAssistant, aioclient_mock) -> None:
    from homeassistant.components.recorder.statistics import statistics_during_period
    from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

    doc = _state()
    doc["workouts"] = [{"id": f"w{i}", "d": (TODAY - timedelta(days=i)).isoformat(), "vol": v, "entries": []}
                       for i, v in ((3, 100), (2, 50), (1, 70))]
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": doc, "rev": 7})
    _mock_all(aioclient_mock)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    # the middle workout is deleted in openGym
    doc2 = _state()
    doc2["workouts"] = [w for w in doc["workouts"] if w["id"] != "w2"]
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": doc2, "rev": 8})
    aioclient_mock.get(f"{URL}/api/data/rev", headers=H, json={"rev": 8})
    _mock_all(aioclient_mock)
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    sid = f"opengym:{entry.entry_id.lower()}_volume"
    stats = await recorder_mock.async_add_executor_job(
        statistics_during_period, hass, dt_util.start_of_local_day(TODAY - timedelta(days=10)), None,
        {sid}, "day", None, {"sum", "state"})
    rows = [(r["state"], r["sum"]) for r in stats[sid]]
    assert rows == [(100, 100), (70, 170)], rows
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_test_event_goes_to_our_connection(hass: HomeAssistant, aioclient_mock) -> None:
    other = {"id": "c_other", "provider": "webhook", "label": "Other hook", "info": {"url": "https://x/…9999"}}
    ours = {"id": "c_ha", "provider": "webhook", "label": "Home Assistant", "info": {"url": "https://ha/api/webhook/…7f3a"}}
    aioclient_mock.get(f"{URL}/api/integrations", headers=H, json={"providers": [], "connections": [other, ours]})
    aioclient_mock.post(f"{URL}/api/integrations/test", headers=H, json={"ok": True})
    entry = await _setup(hass, aioclient_mock)
    await hass.services.async_call("opengym", "trigger_test_event", {}, blocking=True)
    assert _calls(aioclient_mock, "POST", "/api/integrations/test")[-1][2]["id"] == "c_ha"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_html_answer_is_an_error_not_an_empty_profile(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    workouts_before = len(coordinator.data.workouts)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/data/rev", headers=H, json={"rev": 99})
    aioclient_mock.get(f"{URL}/api/data", text="<html>Sign in</html>", headers={"Content-Type": "text/html"})
    _mock_all(aioclient_mock)
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert len(coordinator.data.workouts) == workouts_before  # the last good data stays
    from homeassistant.exceptions import HomeAssistantError
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("opengym", "log_weighin", {"weight": 80}, blocking=True)
    assert not [c for c in aioclient_mock.mock_calls if c[0] == "PUT"]  # nothing was written
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_renewed_token_is_saved_without_reload(hass: HomeAssistant, aioclient_mock) -> None:
    calls = {"n": 0}

    async def me(method, url, data):
        calls["n"] += 1
        if calls["n"] == 1:
            return AiohttpClientMockResponse(method, url, status=500, text="busy")
        return AiohttpClientMockResponse(method, url, headers=H, json={"user": {"id": "u1"}, "token": "tok-new"})

    aioclient_mock.get(f"{URL}/api/me", side_effect=me)
    _mock_all(aioclient_mock)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data
    assert entry.data["token"] == "tok"  # /api/me failed at start-up
    await runtime.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert entry.data["token"] == "tok-new"
    assert entry.runtime_data is runtime  # saved, not reloaded
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_weighin_below_a_higher_goal(hass: HomeAssistant, aioclient_mock) -> None:
    async def put(method, url, data):
        return AiohttpClientMockResponse(method, url, headers=H, json={"ok": True, "rev": 8})

    assert await async_setup_component(hass, "intent", {})
    entry = await _setup(hass, aioclient_mock)
    entry.runtime_data.coordinator.data.raw["targetW"] = 75  # building up
    aioclient_mock.put(f"{URL}/api/data", side_effect=put)
    resp = await intent.async_handle(hass, "t", "OpenGymLogWeight", {"weight": {"value": "68"}}, language="de")
    assert resp.speech["plain"]["speech"] == "68 kg eingetragen. Noch 7 kg zuzunehmen bis zum Ziel."
    assert await hass.config_entries.async_unload(entry.entry_id)
