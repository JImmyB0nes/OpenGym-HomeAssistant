from __future__ import annotations

import json

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from test_smoke import H, URL, WEBHOOK_ID, _entry, _mock_all, _setup


def _issue(hass, entry):
    return ir.async_get(hass).async_get_issue("opengym", f"webhook_unauthenticated_{entry.entry_id}")


OPTIONS = {"poll_interval": 15, "rev_interval": 0, "max_heart_rate": 190}


async def _options(hass, entry, **extra):
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    res = await hass.config_entries.options.async_configure(flow["flow_id"], {**OPTIONS, **extra})
    await hass.async_block_till_done()
    return res


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_secret_can_be_added_in_options(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    assert _issue(hass, entry) is not None
    res = await _options(hass, entry, secret="  s3cret-value  ")
    assert res["type"] == "create_entry"
    assert entry.data["secret"] == "s3cret-value"
    assert "secret" not in entry.options and "remove_secret" not in entry.options
    assert _issue(hass, entry) is None

    await _options(hass, entry, secret="")
    assert entry.data["secret"] == "s3cret-value"

    await _options(hass, entry, remove_secret=True)
    assert entry.data["secret"] == ""
    assert _issue(hass, entry) is not None
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_secret_change_with_other_options(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    await _options(hass, entry, secret="abc-secret", max_heart_rate=180)
    assert entry.data["secret"] == "abc-secret"
    assert entry.options["max_heart_rate"] == 180
    assert _issue(hass, entry) is None
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_reconfigure_url(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.get("https://og2.test/api/config", headers=H, json={"invite_only": False})
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": "https://og2.test/"}
    )
    await hass.async_block_till_done()
    assert result["type"] == "abort" and result["reason"] == "reconfigure_successful"
    assert entry.data["url"] == "https://og2.test"
    assert entry.data["token"] == "tok"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_reconfigure_unreachable_url(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.get("https://bad.test/api/config", exc=TimeoutError())
    result = await hass.config_entries.flow.async_init(
        "opengym", context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"url": "https://bad.test"})
    assert result["type"] == "form" and result["errors"] == {"base": "cannot_connect"}
    assert entry.data["url"] == URL
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_diagnostics_hide_the_webhook_id(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.opengym.diagnostics import async_get_config_entry_diagnostics

    conn = {"id": "c_ha", "provider": "webhook", "label": "Home Assistant", "status": "connected",
            "info": {"url": f"https://ha.example/api/webhook/{WEBHOOK_ID}"}, "failed": 0}
    aioclient_mock.get(f"{URL}/api/integrations", headers=H, json={"providers": [], "connections": [conn]})
    aioclient_mock.get(f"{URL}/api/integrations/log", headers=H, json={"log": [
        {"at": 1, "ev": "workout.finished", "ok": False, "msg": f"POST /api/webhook/{WEBHOOK_ID} failed"}]})
    entry = await _setup(hass, aioclient_mock)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["integrations"][0]["url"] == "https://ha.example/api/webhook/…7f3a"
    assert "…7f3a" in json.dumps(diag["integrations"][0]["log"], ensure_ascii=False)
    assert WEBHOOK_ID not in json.dumps(diag, default=str)
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_fast_tick_auth_error_starts_reauth(hass: HomeAssistant, aioclient_mock, caplog) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.is_admin
    from custom_components.opengym.api import OpenGymUnauthorizedError

    async def admin_users():
        raise OpenGymUnauthorizedError("not signed in")

    coordinator.client.admin_users = admin_users
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler("opengym")
    assert any(f["context"].get("source") == "reauth" for f in flows), flows
    assert "Error doing job" not in caplog.text
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_fast_tick_does_not_rewrite_unchanged_session(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.session is not None
    calls = []
    unsub = coordinator.async_add_listener(lambda: calls.append(1))
    coordinator._session_minute = coordinator._session_minutes()
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    assert calls == []
    coordinator._session_minute = coordinator._session_minutes() - 1
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    assert calls == [1]
    unsub()
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_malformed_state_keeps_entities_available(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_all(aioclient_mock)
    aioclient_mock.get(f"{URL}/api/data", headers=H, json={"state": {
        "workouts": ["x", {"d": "2026-12-01", "entries": {"a": 1}}],
        "bodyweight": ["x"], "week": {"mon": "r"}, "dayPlan": ["x"],
    }, "rev": 3})
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.last_update_success
    assert hass.states.get("sensor.opengym_workouts_this_week").state != "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)
