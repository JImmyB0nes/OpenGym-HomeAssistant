from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from test_smoke import H, URL, _entry, _mock_all, _setup, _state


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_missing_rev_does_not_break_the_refresh(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": _state(), "rev": None})
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.last_update_success
    assert coordinator.rev == 0
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_odd_rev_answer_in_fast_tick(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/data/rev", headers=H, json={"rev": "abc"})
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_json_array_answer_is_treated_as_an_error(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/coach/status", headers=H, json=[])
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.last_update_success
    assert not isinstance(coordinator.coach, list)
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_me_without_user_id_is_retried(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/me", headers=H, json={"user": None})
    entry = await _setup(hass, aioclient_mock)
    assert entry.runtime_data.coordinator.uid is None
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_trigger_test_reports_server_errors(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/integrations", status=500, headers=H, json={"error": "boom"})
    _mock_all(aioclient_mock)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("opengym", "trigger_test_event", {}, blocking=True)
    assert err.value.translation_key == "write_failed"
    assert await hass.config_entries.async_unload(entry.entry_id)
