"""0.13.3: setup retry, malformed extras, raw-byte signature, statistics retry, sentence removal."""
from __future__ import annotations

import hashlib
import hmac
import json
import time

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from test_smoke import H, URL, WEBHOOK_ID, _entry, _mock_all, _setup


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_failed_setup_leaves_no_webhook(hass: HomeAssistant, aioclient_mock, monkeypatch) -> None:
    _mock_all(aioclient_mock)
    entry = _entry()
    entry.add_to_hass(hass)
    real = hass.config_entries.async_forward_entry_setups
    calls = {"n": 0}

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("platform broke")
        return await real(*args, **kwargs)

    monkeypatch.setattr(hass.config_entries, "async_forward_entry_setups", flaky)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert WEBHOOK_ID not in hass.data.get("webhook", {})
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert WEBHOOK_ID in hass.data["webhook"]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_malformed_extra_does_not_fail_the_refresh(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{URL}/api/admin/users", headers=H, json={"users": ["u1", None]})
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.last_update_success
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert hass.states.get("sensor.opengym_last_workout").state != "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_signature_over_raw_bytes(hass: HomeAssistant, aioclient_mock, hass_client_no_auth) -> None:
    _mock_all(aioclient_mock)
    entry = MockConfigEntry(domain="opengym", title="openGym", data={
        "url": URL, "token": "tok", "webhook_id": WEBHOOK_ID, "secret": "s3cret", "auto_webhook": False,
    }, options={"rev_interval": 0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fired = []
    hass.bus.async_listen("opengym_weighin_logged", fired.append)
    body = json.dumps({"id": "d1", "type": "weighin.logged",
                       "data": {"weighin": {"date": "2026-12-16", "weight": 80, "unit": "kg", "note": "Müde"}}},
                      ensure_ascii=False).encode("utf-8")
    ts = int(time.time())
    sig = hmac.new(b"s3cret", f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    client = await hass_client_no_auth()
    resp = await client.post(f"/api/webhook/{WEBHOOK_ID}", data=body, headers={
        "Content-Type": "application/json; charset=latin-1", "X-OpenGym-Signature": f"t={ts},v1={sig}"})
    assert resp.status == 200
    await hass.async_block_till_done()
    assert len(fired) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_failed_statistics_import_is_retried(hass: HomeAssistant, aioclient_mock, monkeypatch) -> None:
    import custom_components.opengym.coordinator as coord_mod

    calls = {"n": 0}

    async def flaky(*args):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("recorder busy")
        return set()

    monkeypatch.setattr(coord_mod, "async_import_statistics", flaky)
    _mock_all(aioclient_mock)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data.coordinator
    assert calls["n"] == 1 and coordinator._stats_digest is None
    coordinator.rev = -1
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert calls["n"] == 2 and coordinator._stats_digest
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_switching_voice_off_reloads_the_agent(hass: HomeAssistant, aioclient_mock) -> None:
    reloads = async_mock_service(hass, "conversation", "reload")
    entry = await _setup(hass, aioclient_mock)
    await hass.async_block_till_done()
    reloads.clear()
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(flow["flow_id"], {
        "poll_interval": 15, "rev_interval": 0, "max_heart_rate": 190,
        "assist_sentences": False, "import_statistics": False, "coach_auto_debrief": False})
    await hass.async_block_till_done()
    assert {c.data["language"] for c in reloads} >= {"de", "en"}
    assert await hass.config_entries.async_unload(entry.entry_id)
