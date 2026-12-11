"""0.12.1: duplicate webhook deliveries, malformed bodies, Swiss German, stuck Coach jobs."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from test_features_012 import CoachServer, _ids, _setup_coach
from test_smoke import TODAY, WEBHOOK_ID, _setup


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_duplicate_and_malformed_deliveries(hass: HomeAssistant, aioclient_mock, hass_client_no_auth, caplog) -> None:
    entry = await _setup(hass, aioclient_mock)
    fired = []
    hass.bus.async_listen("opengym_weighin_logged", fired.append)
    client = await hass_client_no_auth()
    delivery = {"version": 1, "id": "dlv-42", "type": "weighin.logged",
                "data": {"weighin": {"date": TODAY.isoformat(), "weight": 80.4, "unit": "kg"}}}
    for _ in range(3):  # openGym retries with the same delivery id
        assert (await client.post(f"/api/webhook/{WEBHOOK_ID}", json=delivery)).status == 200
    await hass.async_block_till_done()
    assert len(fired) == 1
    # not an object / wrong field types: ignored or tolerated, never a crash
    for body in ([1, 2], "x", {"id": "b1", "type": "workout.finished", "data": [1]},
                 {"id": "b2", "type": "workout.pr", "data": {"records": "x", "workout": 3}}):
        assert (await client.post(f"/api/webhook/{WEBHOOK_ID}", json=body)).status == 200
    await hass.async_block_till_done()
    assert hass.states.get(_ids(hass, entry)["workout_finished"]).attributes["name"] is None
    errors = [r for r in caplog.records if r.levelname in ("ERROR", "CRITICAL")]
    assert not errors, [r.getMessage() for r in errors]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_swiss_german_gets_the_sentences(hass: HomeAssistant, aioclient_mock) -> None:
    pytest.importorskip("home_assistant_intents")
    pytest.importorskip("hassil")
    from homeassistant.components import conversation
    from homeassistant.core import Context

    # the harness shares one config dir between runs: start without the file
    swiss = Path(hass.config.path("custom_sentences", "de-CH", "opengym.yaml"))
    swiss.unlink(missing_ok=True)
    entry = await _setup(hass, aioclient_mock)
    await hass.async_block_till_done()
    assert swiss.exists() and 'language: "de-CH"' in swiss.read_text("utf-8")
    for component in ("homeassistant", "conversation", "intent"):
        assert await async_setup_component(hass, component, {})
    result = await conversation.async_converse(hass, "Wann ist mein nächstes Training?", None, Context(), language="de-CH")
    assert result.response.speech["plain"]["speech"].startswith("Dein nächstes Training ist Push")
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_stuck_coach_job_is_given_up(hass: HomeAssistant, aioclient_mock, monkeypatch) -> None:
    server = CoachServer(polls_until_done=10_000)  # never finishes
    entry = await _setup_coach(hass, aioclient_mock, monkeypatch, server)
    coordinator = entry.runtime_data.coordinator
    res = await hass.services.async_call("opengym", "coach_ask", {"question": "x", "wait": 0},
                                         blocking=True, return_response=True)
    assert res["status"] == "pending" and coordinator.coach_jobs
    coordinator.coach_jobs[res["job_id"]]["started"] = dt_util.utcnow() - timedelta(minutes=16)
    await coordinator._async_fast_tick()
    await hass.async_block_till_done()
    assert not coordinator.coach_jobs
    assert coordinator.coach_results[res["job_id"]] == {
        "status": "failed", "job_id": res["job_id"], "kind": "ask", "question": "x", "error": "timeout"}
    assert hass.states.get(_ids(hass, entry)["coach_event"]).attributes["event_type"] == "failed"
    assert await hass.config_entries.async_unload(entry.entry_id)
