from __future__ import annotations

import hashlib

import pytest
from homeassistant.components.device_automation import InvalidDeviceAutomationConfig
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, intent
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from test_fixes_0131 import _number_extra
from test_smoke import H, URL, WEBHOOK_ID, _entry, _mock_all, _setup, _state

LINGER = pytest.mark.parametrize("expected_lingering_timers", [True])


@LINGER
async def test_today_routine_shows_the_weekly_plan(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    assert hass.states.get("select.opengym_today_s_routine").attributes["weekly_plan"] == "Push"
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_odd_routine_and_weight_data(hass: HomeAssistant, aioclient_mock) -> None:
    doc = _state()
    doc["routines"][0]["ex"] = ["x", {"id": "0025", "sets": "3-4", "reps": 8}, {"id": "0007", "sets": "3"}]
    doc["bodyweight"].append({"d": "2099-01-01", "w": "80"})
    doc["customEx"] = ["x"]
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": doc, "rev": 7})
    entry = await _setup(hass, aioclient_mock)
    nxt = hass.states.get("sensor.opengym_next_session")
    assert nxt.attributes["total_sets"] == 3
    assert hass.states.get("sensor.opengym_last_weigh_in").state == "80.2"
    for key in ("muscle_balance", "goal_weight", "custom_exercises"):
        assert hass.states.get(f"sensor.opengym_{key}") is not None, key
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_member_devices_offer_no_triggers(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.opengym import device_trigger

    entry = await _setup(hass, aioclient_mock, trainer=True)
    reg = dr.async_get(hass)
    own = reg.async_get_device(identifiers={("opengym", entry.entry_id)})
    member = reg.async_get_device(identifiers={("opengym", f"{entry.entry_id}_member_m1")})
    assert len(await device_trigger.async_get_triggers(hass, own.id)) == 3
    assert await device_trigger.async_get_triggers(hass, member.id) == []
    with pytest.raises(InvalidDeviceAutomationConfig):
        await device_trigger.async_attach_trigger(
            hass, {"type": "workout_finished", "device_id": member.id}, None, {}
        )
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_session_expiring_while_the_coach_thinks(hass: HomeAssistant, aioclient_mock, monkeypatch) -> None:
    import custom_components.opengym.coordinator as coord_mod
    from custom_components.opengym.api import OpenGymUnauthorizedError

    monkeypatch.setattr(coord_mod, "COACH_POLL_SECONDS", 0)
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.post(f"{URL}/api/coach/ask", status=202, headers=H, json={"job": {"id": "q1"}})

    async def expired():
        raise OpenGymUnauthorizedError("not signed in")

    monkeypatch.setattr(entry.runtime_data.client, "coach_status", expired)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "opengym", "coach_ask", {"question": "?", "wait": 5}, blocking=True, return_response=True
        )
    assert err.value.translation_key == "coach_failed"
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_own_secret_stops_the_automatic_webhook(hass: HomeAssistant, aioclient_mock) -> None:
    connect = f"{URL}/api/integrations/connect"
    aioclient_mock.post(connect, status=500, headers=H, json={"error": "boom"})
    _mock_all(aioclient_mock)
    entry = MockConfigEntry(domain="opengym", title="openGym", data={
        "url": URL, "token": "tok", "webhook_id": WEBHOOK_ID, "secret": "", "auto_webhook": True,
    }, options={"rev_interval": 0})
    entry.add_to_hass(hass)
    await hass.config.async_update(external_url="https://ha.test")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def connects():
        return len([c for c in aioclient_mock.mock_calls if str(c[1]) == connect])

    assert connects() == 1
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(flow["flow_id"], {
        "poll_interval": 15, "rev_interval": 0, "max_heart_rate": 190, "secret": "my-own-secret"})
    await hass.async_block_till_done()
    assert entry.data["secret"] == "my-own-secret" and entry.data["auto_webhook"] is False
    assert connects() == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_restored_weekly_goal_reaches_the_sensor(hass: HomeAssistant, aioclient_mock) -> None:
    mock_restore_cache_with_extra_data(hass, [
        (State("number.opengym_weekly_workout_goal", "5", {"source": "home_assistant"}), _number_extra(5)),
    ])
    entry = await _setup(hass, aioclient_mock)
    assert entry.runtime_data.coordinator.weekly_goal_override == 5
    assert hass.states.get("sensor.opengym_weekly_goal").attributes["goal"] == 5
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_pounds_above_400(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.opengym.intent import async_setup_intents

    doc = {**_state(), "unit": "lb"}
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": doc, "rev": 7})
    aioclient_mock.put(f"{URL}/api/data", headers=H, json={"rev": 8})
    entry = await _setup(hass, aioclient_mock)
    await async_setup_intents(hass)
    res = await intent.async_handle(
        hass, "test", "OpenGymLogWeight", {"weight": {"value": "420"}}, language="en")
    assert "420" in res.speech["plain"]["speech"]
    goal = hass.data["number"].get_entity("number.opengym_goal_weight")
    assert goal.native_max_value == 880
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
async def test_forearm_target_is_shown(hass: HomeAssistant, aioclient_mock) -> None:
    doc = {**_state(), "muscleTargets": {"forearm": [4, 8]}}
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": doc, "rev": 7})
    entry = await _setup(hass, aioclient_mock)
    found = [s for s in hass.states.async_all("sensor") if "forearm" in s.entity_id and "target" in s.attributes]
    assert [s.attributes["target"] for s in found] == [[4, 8]]
    assert await hass.config_entries.async_unload(entry.entry_id)


@LINGER
@pytest.mark.parametrize(("owner", "reason"), [("u1", "reauth_successful"), ("someone-else", "wrong_account")])
async def test_reauth_checks_the_profile(hass: HomeAssistant, aioclient_mock, owner, reason) -> None:
    aioclient_mock.post(f"{URL}/api/pair/redeem", headers=H, json={"token": "new-token"})
    _mock_all(aioclient_mock)
    base = _entry()
    entry = MockConfigEntry(domain="opengym", title="openGym", data=dict(base.data), options=dict(base.options),
                            unique_id=hashlib.sha256(owner.encode()).hexdigest()[:32])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    flow = await entry.start_reauth_flow(hass)
    res = await hass.config_entries.flow.async_configure(flow["flow_id"], {"code": "123456"})
    await hass.async_block_till_done()
    assert res["reason"] == reason
    assert entry.data["token"] == ("new-token" if owner == "u1" else "tok")
    assert await hass.config_entries.async_unload(entry.entry_id)
