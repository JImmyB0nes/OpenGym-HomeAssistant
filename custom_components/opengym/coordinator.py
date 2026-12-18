from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import logic
from .api import (
    OpenGymApiClient,
    OpenGymError,
    OpenGymFeatureOffError,
    OpenGymUnauthorizedError,
)
from .const import (
    COACH_JOB_TIMEOUT,
    COACH_POLL_SECONDS,
    CONF_COACH_AUTO_DEBRIEF,
    CONF_IMPORT_STATISTICS,
    DEFAULT_COACH_AUTO_DEBRIEF,
    DEFAULT_IMPORT_STATISTICS,
    DOMAIN,
    EVENT_COACH_ANSWER,
    EVENT_COACH_DEBRIEF,
    EVENT_WORKOUT_ENDED,
    EVENT_WORKOUT_STARTED,
    SCAN_INTERVAL,
    TRAINER_INACTIVE_DAYS,
    WATCH_SESSION_WINDOW,
)
from .statistics import async_import_statistics
from .state import OpenGymState, _day

__all__ = ["OpenGymDataCoordinator", "OpenGymState"]

_LOGGER = logging.getLogger(__name__)


class OpenGymDataCoordinator(DataUpdateCoordinator[OpenGymState]):
    def __init__(self, hass: HomeAssistant, entry, client: OpenGymApiClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self.entry = entry
        self.uid: str | None = None
        self.is_admin: bool | None = None
        self.presence: dict[str, Any] | None = None
        self.consecutive_failures = 0
        self.rev: int | None = None
        self.rev_supported = True
        self.full_fetches = 0
        self.rev_skips = 0
        self._unsub_fast: Any = None
        self.nudge: dict[str, Any] | None = None
        self.nudge_supported = True
        self.rest_timer_end: datetime | None = None
        self.rest_timer_seconds: int | None = None
        self.rest_override: int | None = None
        self.import_statistics = bool(
            entry.options.get(CONF_IMPORT_STATISTICS, DEFAULT_IMPORT_STATISTICS)
        )
        self._stats_ids: set[str] = set()
        self._stats_digest: str | None = None
        self.coach_enabled: bool | None = None
        self.coach: dict[str, Any] | None = None
        self.coach_jobs: dict[str, dict[str, Any]] = {}
        self.coach_results: dict[str, dict[str, Any]] = {}
        self.coach_last_answer: dict[str, Any] | None = None
        self.coach_last_debrief: dict[str, Any] | None = None
        self.coach_auto_debrief = bool(
            entry.options.get(CONF_COACH_AUTO_DEBRIEF, DEFAULT_COACH_AUTO_DEBRIEF)
        )
        self.cohort: dict[str, Any] | None = None
        self.trainer_supported: bool | None = None
        self.members: list[dict[str, Any]] = []
        self.weekly_goal_override: int | None = None
        self.session: dict[str, Any] | None = None
        self._session_known = False
        self._session_minute: int | None = None
        self._known_workouts: set[str] | None = None
        self.integrations_enabled: bool | None = None
        self.connections: list[dict[str, Any]] = []
        self.watch_supported: bool | None = None
        self.watch_links: list[dict[str, Any]] = []
        self.watch_queue: dict[str, Any] | None = None
        self.watch_hr: dict[str, Any] | None = None


    def _fail(self, err: OpenGymError) -> UpdateFailed:
        self.consecutive_failures += 1
        if self.consecutive_failures >= 3:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"connection_error_{self.entry.entry_id}",
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="connection_error",
                translation_placeholders={"error": str(err)[:120]},
            )
        return UpdateFailed(f"openGym polling failed: {err}")

    async def _async_update_data(self) -> OpenGymState:
        try:
            if self.data is not None and self.rev_supported and self.rev is not None:
                try:
                    rev = await self.client.get_rev()
                except OpenGymFeatureOffError:
                    self.rev_supported = False
                else:
                    if rev == self.rev:
                        self.rev_skips += 1
                        self._ok()
                        await self._async_update_presence_safe()
                        await self._async_update_extras()
                        self._update_session()
                        return self.data
            state, rev = await self.client.get_state()
            self._ok()
            self.full_fetches += 1
            self.rev = rev
            await self._async_update_presence_safe()
            snapshot = OpenGymState(state)
            snapshot.lang = getattr(self.hass.config, "language", None) or "en"
            snapshot.clock = lambda: dt_util.now().replace(tzinfo=None)
            await self._async_update_extras()
        except OpenGymUnauthorizedError as err:
            self.entry.async_start_reauth(self.hass)
            raise UpdateFailed(f"openGym session invalid: {err}") from err
        except OpenGymError as err:
            raise self._fail(err) from err
        self._update_session()
        self._maybe_auto_debrief(snapshot)
        digest = snapshot.history_digest() if self.import_statistics else None
        if digest is not None and digest != self._stats_digest:
            async def _import(snapshot: OpenGymState = snapshot, digest: str = digest) -> None:
                try:
                    self._stats_ids = await async_import_statistics(
                        self.hass, self.entry.entry_id, self.entry.title or "openGym",
                        snapshot, self._stats_ids,
                    )
                except Exception:  # noqa: BLE001
                    _LOGGER.debug("openGym: statistics import failed", exc_info=True)
                    return
                self._stats_digest = digest

            self.hass.async_create_task(_import(), name="openGym statistics import")
        return snapshot

    def _ok(self) -> None:
        self.consecutive_failures = 0
        ir.async_delete_issue(
            self.hass, DOMAIN, f"connection_error_{self.entry.entry_id}"
        )

    async def _async_update_presence_safe(self) -> None:
        try:
            await self._async_update_presence()
        except OpenGymUnauthorizedError:
            raise
        except Exception:  # noqa: BLE001
            _LOGGER.debug("openGym: presence update failed", exc_info=True)

    async def _async_update_presence(self) -> None:
        if self.uid is None:
            try:
                me = await self.client.me()
            except OpenGymError:
                return
            user = me.get("user")
            uid = user.get("id") if isinstance(user, dict) else None
            if uid is None:
                return
            self.uid = str(uid)
            self._persist_token()
        if self.is_admin is False:
            self.presence = None
            return
        try:
            users = await self.client.admin_users()
        except OpenGymUnauthorizedError:
            raise
        except OpenGymError:
            return
        if users is None:
            self.is_admin = False
            self.presence = None
            return
        self.is_admin = True
        row = next((u for u in users if str(u.get("id")) == self.uid), None)
        self.presence = (row or {}).get("live")

    @callback
    def _persist_token(self) -> None:
        token = self.client.token
        if token and self.entry.data.get("token") != token:
            self.hass.config_entries.async_update_entry(
                self.entry, data={**self.entry.data, "token": token}
            )

    async def _async_update_extras(self) -> None:
        for update in (
            self._async_update_nudge,
            self._async_update_coach,
            lambda: self._async_update_watch(links=True),
            self._async_update_integrations,
            self._async_update_cohort,
            self._async_update_trainer,
        ):
            try:
                await update()
            except OpenGymUnauthorizedError:
                raise
            except Exception:  # noqa: BLE001
                _LOGGER.debug("openGym: optional update failed", exc_info=True)

    async def _async_update_cohort(self) -> None:
        if not self.coach_enabled:
            self.cohort = None
            return
        try:
            data = await self.client.coach_cohort()
        except OpenGymFeatureOffError:
            self.cohort = None
            return
        except OpenGymError as err:
            _LOGGER.debug("openGym: cohort read failed: %s", err)
            return
        self.cohort = data if isinstance(data, dict) else None

    async def _async_update_trainer(self) -> None:
        if self.trainer_supported is False:
            return
        try:
            data = await self.client.trainer_members(TRAINER_INACTIVE_DAYS)
        except OpenGymFeatureOffError:
            self.trainer_supported = False
            self.members = []
            return
        except OpenGymError as err:
            _LOGGER.debug("openGym: trainer members read failed: %s", err)
            return
        self.trainer_supported = True
        self.members = [
            m for m in (data.get("members") if isinstance(data, dict) else None) or []
            if isinstance(m, dict) and isinstance(m.get("member"), dict) and m["member"].get("id")
        ]

    def weekly_goal(self, today) -> int:
        if self.weekly_goal_override:
            return self.weekly_goal_override
        return self.data.planned_sessions(today) if self.data else 0

    @property
    def session_trackable(self) -> bool:
        return bool(self.is_admin) or bool(self.watch_supported and self.watch_links)

    def member(self, member_id: str) -> dict[str, Any] | None:
        return next((m for m in self.members if str(m["member"]["id"]) == member_id), None)


    @callback
    def _update_session(self) -> None:
        now = dt_util.utcnow()
        current: dict[str, Any] | None = None
        if self.presence:
            started = logic.ms_to_dt(self.presence.get("startedAt"))
            current = {
                "source": "presence",
                "name": self.presence.get("name"),
                "started_at": started or (self.session or {}).get("started_at") or now,
            }
        elif self.watch_links:
            stamps = [
                at for ev in (self.watch_queue or {}).get("events") or []
                if isinstance(ev, dict) and (at := logic.ms_to_dt(ev.get("at")))
            ]
            if stamps and (now - max(stamps)).total_seconds() <= WATCH_SESSION_WINDOW:
                current = {
                    "source": "watch",
                    "name": (self.session or {}).get("name"),
                    "started_at": (self.session or {}).get("started_at") or min(stamps),
                }
        previous, self.session = self.session, current
        if not self._session_known:
            self._session_known = True
            return
        if previous is None and current is not None:
            self.hass.bus.async_fire(EVENT_WORKOUT_STARTED, {
                "entry_id": self.entry.entry_id, "name": current["name"],
                "source": current["source"], "started_at": current["started_at"].isoformat(),
            })
        elif previous is not None and current is None:
            minutes = max(0, round((now - previous["started_at"]).total_seconds() / 60))
            self.hass.bus.async_fire(EVENT_WORKOUT_ENDED, {
                "entry_id": self.entry.entry_id, "name": previous["name"],
                "source": previous["source"], "started_at": previous["started_at"].isoformat(),
                "duration_min": minutes,
            })

    async def _async_update_nudge(self) -> None:
        if not self.nudge_supported:
            return
        try:
            self.nudge = await self.client.nudge_check(dt_util.now().date().isoformat())
        except OpenGymFeatureOffError:
            self.nudge_supported = False
            self.nudge = None
        except OpenGymError as err:
            _LOGGER.debug("openGym: nudge-check failed: %s", err)

    async def _async_update_coach(self) -> None:
        if self.coach_enabled is False:
            return
        try:
            self.coach = await self.client.coach_status()
            self.coach_enabled = True
        except OpenGymFeatureOffError:
            self.coach_enabled = False
            self.coach = None
            return
        except OpenGymUnauthorizedError:
            raise
        except OpenGymError as err:
            _LOGGER.debug("openGym: coach status failed: %s", err)
            return
        if self.coach_jobs:
            await self._async_collect_coach_results()


    async def async_start_coach_job(
        self,
        kind: str,
        *,
        question: str | None = None,
        workout_id: str | None = None,
        lang: str | None = None,
        notify: bool = False,
    ) -> str:
        if kind == "ask":
            answer = await self.client.coach_ask(question or "", lang)
        else:
            answer = await self.client.coach_debrief(workout_id, lang)
        job_id = str(((answer or {}).get("job") or {}).get("id") or "")
        if not job_id:
            raise OpenGymError("the Coach queued no job")
        self.coach_enabled = True
        self.coach_results.pop(job_id, None)
        self.coach_jobs[job_id] = {
            "kind": kind, "question": question, "notify": notify, "started": dt_util.utcnow(),
        }
        self.coach = {**(self.coach or {}), "job": {"id": job_id, "kind": kind, "state": "queued"}}
        self.async_update_listeners()
        return job_id

    async def async_wait_coach(self, job_id: str, timeout: float) -> dict[str, Any] | None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(0.0, timeout)
        while True:
            if (result := self.coach_results.get(job_id)) is not None:
                return result
            if loop.time() >= deadline or job_id not in self.coach_jobs:
                return self.coach_results.get(job_id)
            await asyncio.sleep(COACH_POLL_SECONDS)
            await self._async_update_coach()

    @callback
    def coach_notify_when_done(self, job_id: str) -> None:
        if job_id in self.coach_jobs:
            self.coach_jobs[job_id]["notify"] = True

    async def _async_collect_coach_results(self) -> None:
        self._expire_coach_jobs()
        status = self.coach or {}
        pending = status.get("pending") or {}
        pid = str(pending.get("id") or "")
        if pid and pid in self.coach_jobs:
            job = self.coach_jobs.pop(pid)
            if job["kind"] == "ask":
                result = {
                    "status": "answered", "job_id": pid, "question": job.get("question"),
                    "answer": str(pending.get("answer") or pending.get("summary") or ""),
                }
                try:
                    await self.client.coach_resolve()
                except OpenGymError as err:
                    _LOGGER.debug("openGym: could not clear the Coach answer: %s", err)
                self.coach_last_answer = {**result, "at": dt_util.utcnow().isoformat()}
                event = EVENT_COACH_ANSWER
            else:
                result = {"status": "answered", "job_id": pid, **logic.debrief_summary(pending)}
                self.coach_last_debrief = {**result, "at": dt_util.utcnow().isoformat()}
                event = EVENT_COACH_DEBRIEF
            self._coach_done(pid, job, result, event)
        last = status.get("last") or {}
        lid = str(last.get("id") or "")
        if lid and lid in self.coach_jobs and last.get("outcome") in (
            "failed", "dismissed", "expired", "nochange",
        ):
            job = self.coach_jobs.pop(lid)
            result = {
                "status": "failed", "job_id": lid, "kind": job["kind"],
                "question": job.get("question"),
                "error": str(last.get("message") or last.get("reading") or last.get("errorClass") or last.get("outcome")),
            }
            self._coach_done(
                lid, job, result, EVENT_COACH_ANSWER if job["kind"] == "ask" else EVENT_COACH_DEBRIEF
            )

    @callback
    def _expire_coach_jobs(self) -> None:
        now = dt_util.utcnow()
        for job_id, job in list(self.coach_jobs.items()):
            if (now - job["started"]).total_seconds() < COACH_JOB_TIMEOUT:
                continue
            del self.coach_jobs[job_id]
            result = {
                "status": "failed", "job_id": job_id, "kind": job["kind"],
                "question": job.get("question"), "error": "timeout",
            }
            self._coach_done(
                job_id, job, result, EVENT_COACH_ANSWER if job["kind"] == "ask" else EVENT_COACH_DEBRIEF
            )

    @callback
    def _coach_done(self, job_id: str, job: dict[str, Any], result: dict[str, Any], event: str | None) -> None:
        self.coach_results[job_id] = result
        while len(self.coach_results) > 20:
            self.coach_results.pop(next(iter(self.coach_results)))
        if event:
            self.hass.bus.async_fire(event, {**result, "entry_id": self.entry.entry_id})
        if job.get("notify"):
            from homeassistant.components import persistent_notification

            lang = getattr(self.hass.config, "language", None)
            title, message = logic.coach_notification(job["kind"], result, lang)
            persistent_notification.async_create(
                self.hass, message, title, f"{DOMAIN}_coach_{job_id}"
            )
        self.async_update_listeners()

    @callback
    def _maybe_auto_debrief(self, snapshot: OpenGymState) -> None:
        ids = {str(w.get("id")) for w in snapshot.workouts if w.get("id") is not None}
        known, self._known_workouts = self._known_workouts, ids
        if known is None or not self.coach_auto_debrief or not self.coach_enabled:
            return
        today = dt_util.now().date()
        fresh = [
            w for w in snapshot.workouts
            if w.get("id") is not None and str(w.get("id")) not in known
            and (day := _day(w.get("d"))) is not None and (today - day).days <= 1
        ]
        if not fresh:
            return
        workout_id = str(fresh[-1]["id"])

        async def _debrief() -> None:
            try:
                await self.async_start_coach_job(
                    "debrief", workout_id=workout_id,
                    lang=getattr(self.hass.config, "language", None),
                )
            except OpenGymError as err:
                _LOGGER.info("openGym: automatic Coach debrief not started (%s)", err)

        self.hass.async_create_task(_debrief(), name="openGym Coach debrief")

    async def _async_update_watch(self, links: bool = False) -> bool:
        if self.watch_supported is False:
            return False
        before = (self.watch_hr, len(self.watch_links))
        try:
            if links:
                self.watch_links = await self.client.watch_links()
                self.watch_supported = True
            if self.watch_links:
                self.watch_queue = await self.client.watch_events()
                self.watch_hr = logic.latest_watch_hr(
                    (self.watch_queue or {}).get("events")
                ) or self.watch_hr
            else:
                self.watch_queue = None
                self.watch_hr = None
        except OpenGymFeatureOffError:
            self.watch_supported = False
            self.watch_links, self.watch_queue, self.watch_hr = [], None, None
        except OpenGymUnauthorizedError:
            raise
        except OpenGymError as err:
            _LOGGER.debug("openGym: watch read failed: %s", err)
        return before != (self.watch_hr, len(self.watch_links))

    async def _async_update_integrations(self) -> None:
        if self.integrations_enabled is False:
            return
        try:
            data = await self.client.list_integrations_optional()
        except OpenGymFeatureOffError:
            self.integrations_enabled = False
            self.connections = []
            return
        except OpenGymError as err:
            _LOGGER.debug("openGym: integrations read failed: %s", err)
            return
        self.integrations_enabled = True
        self.connections = logic.our_connections(
            data.get("connections") or [], self.entry.data.get("webhook_id")
        )
        issue_id = f"webhook_delivery_failed_{self.entry.entry_id}"
        failing = next((c for c in self.connections if logic.failing_connection(c)), None)
        if failing:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=True,
                severity=ir.IssueSeverity.WARNING,
                translation_key="webhook_delivery_failed",
                translation_placeholders={
                    "label": str(failing.get("label") or "Home Assistant"),
                    "failed": str(failing.get("failed") or 0),
                    "error": str((failing.get("lastError") or {}).get("msg") or "-")[:160],
                },
                data={"entry_id": self.entry.entry_id, "connection_id": failing.get("id")},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)


    @callback
    def async_start_fast_tick(self, seconds: int) -> None:
        self.async_stop_fast_tick()
        if seconds and seconds > 0:
            self._unsub_fast = async_track_time_interval(
                self.hass, self._async_fast_tick, timedelta(seconds=seconds),
                name=f"openGym fast tick {self.entry.entry_id}",
            )

    @callback
    def async_stop_fast_tick(self) -> None:
        if self._unsub_fast:
            self._unsub_fast()
            self._unsub_fast = None

    async def _async_fast_tick(self, _now: Any = None) -> None:
        try:
            await self._async_fast_tick_inner()
        except OpenGymUnauthorizedError:
            _LOGGER.debug("openGym: session invalid during the fast check, starting re-login")
            self.entry.async_start_reauth(self.hass)

    async def _async_fast_tick_inner(self) -> None:
        if self.data is None or not self.last_update_success:
            return
        if self.rev_supported:
            try:
                rev = await self.client.get_rev()
            except OpenGymFeatureOffError:
                self.rev_supported = False
            except OpenGymUnauthorizedError:
                raise
            except OpenGymError as err:
                _LOGGER.debug("openGym: rev check failed: %s", err)
                return
            else:
                if rev != self.rev:
                    await self.async_request_refresh()
                    return
        changed = False
        if self.is_admin:
            old = self.presence
            await self._async_update_presence_safe()
            changed |= old != self.presence
        changed |= await self._async_update_watch()
        if self.coach_jobs:
            self._expire_coach_jobs()
        if self.coach_enabled and ((self.coach or {}).get("job") or self.coach_jobs):
            old_coach = self.coach
            await self._async_update_coach()
            changed |= old_coach != self.coach
        if self.rest_timer_end and dt_util.utcnow() >= self.rest_timer_end:
            self.rest_timer_end = None
            changed = True
        before = self.session
        self._update_session()
        changed |= before != self.session
        if self.session is not None:
            minute = self._session_minutes()
            changed |= minute != self._session_minute
            self._session_minute = minute
        else:
            self._session_minute = None
        if changed:
            self.async_update_listeners()

    def _session_minutes(self) -> int:
        session = self.session or {}
        started = session.get("started_at")
        if not isinstance(started, datetime):
            return 0
        return max(0, int((dt_util.utcnow() - started).total_seconds() // 60))

    def rest_default_seconds(self) -> float | None:
        if self.rest_override:
            return float(self.rest_override)
        return self.data.rest_seconds() if self.data else None

    @callback
    def set_rest_timer(self, seconds: int | None) -> None:
        self.rest_timer_seconds = seconds
        self.rest_timer_end = (
            dt_util.utcnow() + timedelta(seconds=seconds) if seconds else None
        )
        self.async_update_listeners()

    @callback
    def ingest_event(self, event_type: str, event: dict[str, Any]) -> None:
        if self.data:
            self.hass.async_create_task(self.async_request_refresh())
