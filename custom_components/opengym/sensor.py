"""Sensor platform for the openGym integration."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import logic
from .const import (
    CONF_MAX_HEART_RATE,
    DEFAULT_MAX_HEART_RATE,
    FATIGUE_HALF_LIFE_DEFAULT_H,
    FATIGUE_HALF_LIFE_H,
    INTEGRATION_VERSION,
    MUSCLES,
)
from .coordinator import OpenGymDataCoordinator
from .state import OpenGymState
from .device_info import (
    member_device_info,
    open_gym_device_info,
    prune_entities,
    suggested_entity_id,
    suggested_member_entity_id,
)

# (key, kind) — kind selects the value function below; names come from
# the translations (entity.sensor.<key>.name).
STATIC_SENSORS = (
    ("last_workout", "workout"),
    ("last_record", "record"),
    ("last_weighin", "weighin"),
    ("week_volume", "volume"),
    ("week_workouts", "count"),
    ("streak", "streak"),
    ("week_streak", "week_streak"),
    ("next_session", "next"),
    ("total_lifting", "total"),
    ("goal_weight", "goal"),
    ("days_since_workout", "days_since"),
    ("personal_records", "prs"),
    ("workout_heart_rate", "hr"),
    ("best_one_rm", "one_rm"),
    ("custom_exercises", "custom_ex"),
    ("muscle_balance", "balance"),
    ("muscle_fatigue", "fatigue"),
    ("week_history", "history"),
    ("recommendation", "recommend"),
    ("weekly_goal", "weekly_goal"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up openGym sensors."""
    coordinator: OpenGymDataCoordinator = entry.runtime_data.coordinator
    entities: list[SensorEntity] = [
        OpenGymSensor(coordinator, entry, key, kind)
        for key, kind in STATIC_SENSORS
    ]
    entities += [
        MuscleDaysSensor(coordinator, entry, muscle) for muscle in MUSCLES
    ]
    # (11) long-term statistics: weekly sets per muscle
    entities += [
        MuscleWeeklySetsSensor(coordinator, entry, muscle)
        for muscle in MUSCLES
    ]
    # (2) rest timer started from HA; live progress needs admin presence
    entities.append(RestTimerSensor(coordinator, entry))
    if coordinator.is_admin:
        entities.append(LiveProgressSensor(coordinator, entry))
    elif coordinator.is_admin is False:
        prune_entities(hass, entry, "sensor", ("live_progress",))
    # (8) Coach — only when the instance runs it (503 "off" / 404 = not created)
    if coordinator.coach_enabled:
        entities.append(CoachStatusSensor(coordinator, entry))
    elif coordinator.coach_enabled is False:
        prune_entities(hass, entry, "sensor", ("coach_status",))
    if coordinator.coach_enabled:
        entities.append(CohortSensor(coordinator, entry))
    elif coordinator.coach_enabled is False:
        prune_entities(hass, entry, "sensor", ("comparison",))
    if coordinator.watch_supported is False or (
        coordinator.watch_supported and not coordinator.watch_links
    ):
        # no watch paired: its sensors come back by themselves once one is
        prune_entities(hass, entry, "sensor", ("watch_paired", "watch_heart_rate", "watch_hr_zone"))
    async_add_entities(entities)

    # (12) watch — only once a watch is actually paired. A watch paired later
    # adds its sensors on the next poll, no reload needed.
    added = False

    @callback
    def _add_watch_sensors() -> None:
        nonlocal added
        if added or not coordinator.watch_supported or not coordinator.watch_links:
            return
        added = True
        async_add_entities([
            WatchPairedSensor(coordinator, entry),
            WatchHeartRateSensor(coordinator, entry),
            WatchHeartRateZoneSensor(coordinator, entry),
        ])

    _add_watch_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_watch_sensors))

    if coordinator.is_admin is False and (
        coordinator.watch_supported is False or (coordinator.watch_supported and not coordinator.watch_links)
    ):
        # no live presence and no watch: these come back by themselves once possible
        prune_entities(hass, entry, "sensor", ("workout_duration",))
    # (0.13) session duration: live presence (admin) or a paired watch
    session_added = False

    @callback
    def _add_session_sensor() -> None:
        nonlocal session_added
        if session_added or not coordinator.session_trackable:
            return
        session_added = True
        async_add_entities([WorkoutDurationSensor(coordinator, entry)])

    _add_session_sensor()
    entry.async_on_unload(coordinator.async_add_listener(_add_session_sensor))

    # (0.13) trainer view: one device per member, added as members appear
    known_members: set[str] = set()

    @callback
    def _add_member_sensors() -> None:
        new = []
        for row in coordinator.members:
            member_id = str(row["member"]["id"])
            if member_id in known_members:
                continue
            known_members.add(member_id)
            new += [MemberSensor(coordinator, entry, row, key) for key in MEMBER_SENSORS]
        if new:
            async_add_entities(new)

    _add_member_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_member_sensors))


class OpenGymSensor(CoordinatorEntity[OpenGymDataCoordinator], SensorEntity):
    """A sensor derived from the polled openGym state (and live webhooks)."""

    _attr_has_entity_name = True
    # Card data (muscle balance, weekly history, next workout): kilobytes per
    # change that the cards read from the live state. Keep them out of the
    # recorder so the history database does not grow with every update.
    _unrecorded_attributes = frozenset({
        "targets", "last_trained", "best_1rm", "fatigue", "planned", "planned_week",
        "day_view", "history", "trends", "weight_trend", "weeks", "exercise_list",
    })

    def __init__(self, coordinator, entry, key: str, kind: str) -> None:
        super().__init__(coordinator)
        self._key = key
        self._kind = kind
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "sensor", self._attr_translation_key)
        self._entry_id = entry.entry_id
        if kind == "weighin":
            self._attr_device_class = SensorDeviceClass.WEIGHT
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif kind == "goal":
            self._attr_device_class = SensorDeviceClass.WEIGHT
            self._attr_icon = "mdi:flag-checkered"
        elif kind == "days_since":
            self._attr_native_unit_of_measurement = UnitOfTime.DAYS
            self._attr_icon = "mdi:calendar-remove"
        elif kind == "prs":
            self._attr_icon = "mdi:medal"
        elif kind == "hr":
            self._attr_native_unit_of_measurement = "bpm"
            self._attr_icon = "mdi:heart-pulse"
        elif kind == "one_rm":
            self._attr_icon = "mdi:weight"
        elif kind == "custom_ex":
            self._attr_icon = "mdi:pencil-ruler"
        elif kind == "balance":
            self._attr_icon = "mdi:human-handsup"
            # Weekly volume resets each week — a measurement, not a counter.
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = "sets"
        elif kind == "fatigue":
            self._attr_icon = "mdi:sleep"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = "×"
        elif kind == "week_streak":
            self._attr_icon = "mdi:fire"
            self._attr_native_unit_of_measurement = "wk"
        elif kind == "weekly_goal":
            self._attr_icon = "mdi:bullseye-arrow"
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif kind == "recommend":
            self._attr_icon = "mdi:lightbulb-on-outline"
        elif kind == "history":
            self._attr_icon = "mdi:grid"
            self._attr_native_unit_of_measurement = "wk"
        elif kind == "total":
            # cumulative, but openGym lets users delete workouts — a deleted
            # session would make TOTAL_INCREASING book a negative jump in the
            # statistics; a measurement just tracks the running total
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif kind == "volume":
            # resets every Monday — a measurement, not a growing counter
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif kind == "count":
            # resets every Monday like week_volume; TOTAL without last_reset
            # would book the drop as negative workouts in the statistics
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif kind == "streak":
            self._attr_native_unit_of_measurement = UnitOfTime.DAYS
            self._attr_icon = "mdi:fire"
        elif kind == "next":
            self._attr_icon = "mdi:calendar-clock"
        elif kind == "record":
            self._attr_icon = "mdi:trophy"
        elif kind == "workout":
            self._attr_icon = "mdi:weight-lifter"

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def icon(self) -> str | None:
        if self._kind == "next":
            state = self.coordinator.data
            nxt = state.next_session(dt_util.now().date()) if state else None
            return logic.routine_icon(nxt[0].get("emoji")) if nxt else "mdi:calendar-blank"
        return super().icon

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._kind in ("weighin", "volume", "total", "goal", "one_rm"):
            state = self.coordinator.data
            if state and state.unit == "lb":
                return UnitOfMass.POUNDS
            return UnitOfMass.KILOGRAMS
        return super().native_unit_of_measurement

    @property
    def native_value(self) -> Any:
        state: OpenGymState | None = self.coordinator.data
        if state is None:
            return None
        today = dt_util.now().date()
        if self._kind == "workout":
            w = state.last_workout()
            if not w:
                return None
            name = w.get("name") or "Workout"
            return name
        if self._kind == "record":
            w = state.last_workout()
            prs = (w or {}).get("prs") or []
            if not prs:
                return None
            return f"{len(prs)} record(s) in {w.get('name', 'workout')}"
        if self._kind == "weighin":
            b = state.last_weighin()
            return b.get("w") if b else None
        if self._kind == "volume":
            return round(state.week_volume(today), 1)
        if self._kind == "count":
            return state.week_count(today)
        if self._kind == "streak":
            return state.streak(today)
        if self._kind == "week_streak":
            return state.week_streak(today)["current"]
        if self._kind == "next":
            nxt = state.next_session(today)
            if not nxt:
                return "Rest"
            routine, day = nxt
            return f"{routine.get('name', '?')} · {day.isoformat()}"
        if self._kind == "total":
            return round(sum(w.get("vol") or 0 for w in state.workouts), 0)
        if self._kind == "goal":
            return state.goal_weight()
        if self._kind == "days_since":
            day = state.last_workout_day()
            return (dt_util.now().date() - day).days if day else None
        if self._kind == "prs":
            return len(state.pr_map())
        if self._kind == "hr":
            hr = state.last_workout_hr()
            return hr["avg"] if hr else None
        if self._kind == "one_rm":
            best = state.best_1rm()
            return round(max(best.values()), 1) if best else None
        if self._kind == "custom_ex":
            return state.custom_ex_count()
        if self._kind == "balance":
            # the 14 groups the weekly_sets_* sensors report, not openGym's
            # extra map slugs — otherwise this total and the sensors disagree
            return round(sum(state.tracked_week_sets(dt_util.now().date()).values()), 1)
        if self._kind == "fatigue":
            values = state.fatigue(dt_util.now().date())
            return sum(1 for v in values.values() if v > 0.5)
        if self._kind == "history":
            return sum(1 for w in state.week_history(dt_util.now().date()) if w["workouts"])
        if self._kind == "recommend":
            return logic.recommendation_state(state.recommendation(dt_util.now().date()), state.lang)
        if self._kind == "weekly_goal":
            goal = self.coordinator.weekly_goal(dt_util.now().date())
            done = state.week_count(dt_util.now().date())
            return round(100 * done / goal) if goal else None
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.data
        if state is None:
            return {}
        if self._kind == "workout":
            w = state.last_workout() or {}
            return {
                "date": w.get("d"),
                "volume": w.get("vol"),
                "sets": sum(
                    len(e.get("sets") or [])
                    for e in w.get("entries") or []
                ),
            }
        if self._kind == "week_streak":
            info = state.week_streak(dt_util.now().date())
            return {"best": info["best"], "freezes": info["freezes"], "this_week_done": info["this_week_done"]}
        if self._kind == "next":
            nxt = state.next_workout(dt_util.now().date())
            if nxt:
                # `exercises` stays the count (pre-0.10 automations); details below.
                return {
                    "routine_id": nxt["routine_id"],
                    "exercises": len(nxt["exercises"]),
                    "date": nxt["date"],
                    "name": nxt["name"],
                    "emoji": nxt["emoji"],
                    "glyph": nxt["glyph"],
                    "icon": nxt["icon"],
                    "days_until": nxt["days_until"],
                    "total_sets": nxt["total_sets"],
                    "muscles": nxt["muscles"],
                    "exercise_list": nxt["exercises"],
                    "rest_sec": self.coordinator.rest_default_seconds(),
                    "unit": state.unit,
                    "entry_id": self._entry_id,
                }
        if self._kind == "weighin":
            b = state.last_weighin() or {}
            return {"date": b.get("d")}
        if self._kind == "goal":
            goal = state.goal_weight()
            current = (state.last_weighin() or {}).get("w")
            if goal is None:
                return {}
            result = {"goal": goal}
            if current is not None:
                result["current"] = current
                result["delta"] = round(current - goal, 1)
                result["at_or_below_goal"] = current <= goal  # kept for old automations
                # like openGym: reached within 0.05, else "gain" or "lose"
                result["status"] = logic.goal_status(current, goal)
                result["reached"] = result["status"] == "reached"
            return result
        if self._kind == "prs":
            pr_map = state.pr_map()
            return {
                state.exercise_name(ex_id, state.lang): f"{info['weight']}{state.unit}"
                + (f" ({info['date']})" if info.get("date") else "")
                for ex_id, info in sorted(pr_map.items())
            }
        if self._kind == "hr":
            hr = state.last_workout_hr()
            return hr or {}
        if self._kind == "days_since":
            day = state.last_workout_day()
            return {"last_workout": day.isoformat() if day else None}
        if self._kind == "one_rm":
            return {
                state.exercise_name(ex_id, state.lang): round(est, 1)
                for ex_id, est in sorted(state.best_1rm().items(), key=lambda kv: -kv[1])
            }
        if self._kind == "custom_ex":
            return {
                str(ex.get("id")): ex.get("n")
                for ex in (state.raw.get("customEx") or [])
                if ex.get("n")
            }
        if self._kind == "balance":
            today = dt_util.now().date()
            targets = state.muscle_targets()
            fatigue_map = state.fatigue(today)
            goal = state.goal_weight()
            current = (state.last_weighin() or {}).get("w")
            return {
                "week_start": state.week_start(today).isoformat(),
                # per-muscle detail keeps openGym's full map (incl. serratus,
                # obliques, hip-flexors, tibialis) so the body map stays true
                "sets": state.week_sets(today),
                "targets": {m: list(r) for m, r in targets.items()},
                "last_trained": state.muscle_last_days(today),
                "best_1rm": {
                    m: round(v, 1) for m, v in state.best_muscle_1rm().items()
                },
                "fatigue": fatigue_map,
                "planned": state.planned_muscles(today),
                "planned_week": state.planned_week(today),
                "day_view": state.day_view(today),
                "history": state.week_history(today),
                "trends": state.muscle_trends(today),
                # (6) card stats
                "week_prs": state.week_prs(today),
                "weight_trend": state.weight_trend(),
                "goal_weight": goal,
                "goal_delta": (
                    round(current - goal, 1)
                    if goal is not None and current is not None
                    else None
                ),
                "last_hr": state.last_workout_hr(),
                # (5) lets the card ask *this* entry for muscle details
                "entry_id": self._entry_id,
                "version": INTEGRATION_VERSION,
                "unit": state.unit,
            }
        if self._kind == "fatigue":
            today = dt_util.now().date()
            fatigue_map = state.fatigue(today)
            return {
                m: {
                    "value": v,
                    "state": state.fatigue_state(v),
                    "half_life_h": FATIGUE_HALF_LIFE_H.get(m, FATIGUE_HALF_LIFE_DEFAULT_H),
                }
                for m, v in sorted(fatigue_map.items(), key=lambda kv: -kv[1])
            }
        if self._kind == "history":
            return {"weeks": state.week_history(dt_util.now().date())}
        if self._kind == "weekly_goal":
            today = dt_util.now().date()
            goal = self.coordinator.weekly_goal(today)
            done = state.week_count(today)
            return {
                "done": done,
                "goal": goal,
                "remaining": max(0, goal - done) if goal else None,
                "reached": bool(goal) and done >= goal,
                "planned": state.planned_sessions(today),
                "week_start": state.week_start(today).isoformat(),
            }
        if self._kind == "recommend":
            rec = state.recommendation(dt_util.now().date())
            return {
                "kind": rec["kind"],
                "muscles": rec["muscles"],
                "fatigued": rec["fatigued"],
                "routine": rec["routine"],
                "routine_id": rec["routine_id"],
                "scores": rec["scores"],
                "text": logic.recommendation_text(rec, state.lang),
            }
        return {}


class MuscleDaysSensor(CoordinatorEntity[OpenGymDataCoordinator], SensorEntity):
    """Days since a muscle group was last trained (999 = never)."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_icon = "mdi:human-handsup"

    def __init__(self, coordinator, entry, muscle: str) -> None:
        super().__init__(coordinator)
        self._muscle = muscle
        self._attr_translation_key = f"muscle_{muscle.replace('-', '_')}"
        self._attr_unique_id = f"{entry.entry_id}_muscle_{muscle}"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def native_value(self) -> int | None:
        state = self.coordinator.data
        if state is None:
            return None
        return state.muscle_days(dt_util.now().date()).get(self._muscle)


class _Base(CoordinatorEntity[OpenGymDataCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key: str) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "sensor", self._attr_translation_key)


class MuscleWeeklySetsSensor(_Base):
    """Effective sets this week for one muscle — recorded as long-term statistics."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "sets"
    _attr_icon = "mdi:chart-bar"
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, entry, muscle: str) -> None:
        super().__init__(coordinator, entry, f"weekly_sets_{muscle.replace('-', '_')}")
        self._muscle = muscle
        # openGym's map spells forearms `forearm`
        self._slugs = OpenGymState._tracked_slugs(muscle)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def native_value(self) -> float | None:
        state = self.coordinator.data
        if state is None:
            return None
        sets = state.week_sets(dt_util.now().date())
        return round(sum(sets.get(s, 0) for s in self._slugs), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.data
        if state is None:
            return {}
        today = dt_util.now().date()
        last = state.week_sets(today, -1)
        target = state.muscle_targets().get(self._muscle)
        return {
            "week_start": state.week_start(today).isoformat(),
            "last_week": round(sum(last.get(s, 0) for s in self._slugs), 1),
            "target": list(target) if target else None,
        }


class LiveProgressSensor(_Base):
    """Progress of the workout running in openGym right now (admin presence)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:progress-check"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "live_progress")

    @property
    def available(self) -> bool:
        # openGym only shares presence with admins (GET /api/admin/users)
        return self.coordinator.last_update_success

    @property
    def native_value(self) -> int | None:
        if not self.coordinator.presence:
            return 0
        return logic.presence_progress(self.coordinator.presence)["progress"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        p = self.coordinator.presence
        if not p:
            return {"active": False}
        return {"active": True, "name": p.get("name"), **logic.presence_progress(p)}


class RestTimerSensor(_Base):
    """Rest timer started from Home Assistant: `idle` or `running`.

    Local state, so it is never unavailable; the end time is the `ends_at`
    attribute.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["idle", "running"]

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "rest_timer")

    @property
    def available(self) -> bool:
        return True

    @property
    def icon(self) -> str:
        return "mdi:timer-sand" if self.coordinator.rest_timer_end else "mdi:timer-outline"

    @property
    def native_value(self) -> str:
        end = self.coordinator.rest_timer_end
        return "running" if end and end > dt_util.utcnow() else "idle"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.data
        end = self.coordinator.rest_timer_end
        running = bool(end and end > dt_util.utcnow())
        return {
            "ends_at": end.isoformat() if running else None,
            "remaining": max(0, round((end - dt_util.utcnow()).total_seconds())) if running else 0,
            "seconds": self.coordinator.rest_timer_seconds if running else None,
            "default_seconds": self.coordinator.rest_default_seconds() if state else None,
        }


class CoachStatusSensor(_Base):
    """openGym Coach: idle, queued, running or a proposal waiting for you."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["idle", "queued", "running", "proposal"]
    _attr_icon = "mdi:account-tie-voice"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "coach_status")

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and bool(self.coordinator.coach_enabled)

    @property
    def native_value(self) -> str | None:
        return logic.coach_summary(self.coordinator.coach)["state"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        summary = logic.coach_summary(self.coordinator.coach)
        summary.pop("state")
        # results of Coach jobs started from HA (opengym.coach_ask / coach_debrief)
        summary["last_answer"] = self.coordinator.coach_last_answer
        summary["last_debrief"] = self.coordinator.coach_last_debrief
        return summary


class _WatchBase(_Base):
    """Created once a watch is paired; afterwards unknown (not unavailable)
    while no watch is linked or nothing was measured yet."""

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success


class WatchPairedSensor(_WatchBase):
    """Number of paired watches (GET /api/watch/links)."""

    _attr_icon = "mdi:watch"
    _attr_native_unit_of_measurement = "watches"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "watch_paired")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.watch_links)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        links = self.coordinator.watch_links
        seen = [link.get("seen") for link in links if isinstance(link.get("seen"), (int, float))]
        return {
            "watches": [{"name": link.get("name"), "seen": link.get("seen")} for link in links],
            "last_seen": dt_from_ms(max(seen)) if seen else None,
            "queued_events": len((self.coordinator.watch_queue or {}).get("events") or []),
        }


class WatchHeartRateSensor(_WatchBase):
    """Newest heart rate the watch reported (set or rest HR)."""

    _attr_native_unit_of_measurement = "bpm"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:heart-pulse"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "watch_heart_rate")

    @property
    def native_value(self) -> int | None:
        hr = self.coordinator.watch_hr
        return hr["avg"] if hr and self.coordinator.watch_links else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        hr = self.coordinator.watch_hr or {}
        return {
            "max": hr.get("max"),
            "phase": hr.get("phase"),
            "event": hr.get("type"),
            "measured_at": dt_from_ms(hr["at"]) if hr.get("at") else None,
        }


class WatchHeartRateZoneSensor(_WatchBase):
    """Heart-rate zone 1-5 (% of max HR from the integration options)."""

    _attr_icon = "mdi:heart-flash"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "watch_hr_zone")

    @property
    def _max_hr(self) -> float:
        return float(self._entry.options.get(CONF_MAX_HEART_RATE, DEFAULT_MAX_HEART_RATE))

    @property
    def native_value(self) -> int | None:
        hr = self.coordinator.watch_hr
        if not hr or not self.coordinator.watch_links:
            return None
        return logic.hr_zone(hr["avg"], self._max_hr)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"max_heart_rate": self._max_hr, **logic.hr_zone_bounds(self._max_hr)}


def dt_from_ms(ms: float) -> str:
    """openGym timestamps are epoch milliseconds."""
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


class CohortSensor(_Base):
    """How you sit against everyone on the instance who shares (Coach cohort)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:account-group"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "comparison")

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and bool(self.coordinator.coach_enabled)

    @property
    def native_value(self) -> int | None:
        cohort = self.coordinator.cohort or {}
        rank = cohort.get("rankPct") if cohort.get("ok") else None
        return rank if isinstance(rank, (int, float)) and not isinstance(rank, bool) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cohort = self.coordinator.cohort or {}
        spw = cohort.get("sessionsPerWeek") if isinstance(cohort.get("sessionsPerWeek"), dict) else {}
        state = self.coordinator.data
        return {
            "reason": logic.cohort_reason(cohort) if self.coordinator.cohort is not None else "off",
            "people": cohort.get("people"),
            "sessions_per_week": spw.get("you"),
            "sessions_per_week_median": spw.get("median"),
            "unit": cohort.get("unit"),
            "exercises": [
                {k: ex.get(k) for k in ("id", "name", "you", "median", "people")}
                for ex in (cohort.get("exercises") or [])[:20] if isinstance(ex, dict)
            ],
            "text": logic.cohort_text(self.coordinator.cohort, state.lang if state else None),
        }


class WorkoutDurationSensor(_Base):
    """Minutes into the session running right now (None outside a session)."""

    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_icon = "mdi:timer-play-outline"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "workout_duration")

    @property
    def available(self) -> bool:
        # admin rights gone / watch unpaired: unavailable now, removed at the next start
        return self.coordinator.last_update_success and self.coordinator.session_trackable

    @property
    def native_value(self) -> int | None:
        session = self.coordinator.session
        if not session:
            return None
        return max(0, int((dt_util.utcnow() - session["started_at"]).total_seconds() // 60))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        session = self.coordinator.session or {}
        return {
            "active": bool(session),
            "name": session.get("name"),
            "source": session.get("source"),
            "started_at": session["started_at"].isoformat() if session.get("started_at") else None,
        }


# (key, unit, icon) of the sensors every member device gets
MEMBER_SENSORS = {
    "member_last_workout": (None, "mdi:calendar-check"),
    "member_idle_days": (UnitOfTime.DAYS, "mdi:calendar-remove"),
    "member_week_streak": ("wk", "mdi:fire"),
    "member_week_workouts": (None, "mdi:dumbbell"),
    "member_weight": ("weight", "mdi:scale-bathroom"),
}


class MemberSensor(CoordinatorEntity[OpenGymDataCoordinator], SensorEntity):
    """One number of one member (trainer view). Unknown where the member does
    not share that category, unavailable once the connection ended."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, row: dict[str, Any], key: str) -> None:
        super().__init__(coordinator)
        self._member_id = str(row["member"]["id"])
        name = row["member"].get("name")
        self._key = key
        unit, icon = MEMBER_SENSORS[key]
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_member_{self._member_id}_{key}"
        self._attr_device_info = member_device_info(entry, self._member_id, name)
        self.entity_id = suggested_member_entity_id(entry, "sensor", name, key)
        if key == "member_last_workout":
            self._attr_device_class = SensorDeviceClass.DATE
        elif key == "member_weight":
            self._attr_device_class = SensorDeviceClass.WEIGHT
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif unit:
            self._attr_native_unit_of_measurement = unit

    @property
    def _summary(self) -> dict[str, Any] | None:
        row = self.coordinator.member(self._member_id)
        summary = (row or {}).get("summary")
        return summary if isinstance(summary, dict) else None

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.member(self._member_id) is not None

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._key == "member_weight":
            return UnitOfMass.POUNDS if (self._summary or {}).get("unit") == "lb" else UnitOfMass.KILOGRAMS
        return super().native_unit_of_measurement

    @property
    def native_value(self) -> Any:
        s = self._summary or {}
        if self._key == "member_last_workout":
            try:
                return date.fromisoformat(str(s.get("lastWorkout"))[:10]) if s.get("lastWorkout") else None
            except ValueError:
                return None
        if self._key == "member_idle_days":
            return s.get("idleDays") if isinstance(s.get("idleDays"), int) else None
        if self._key == "member_week_streak":
            return s.get("streak") if isinstance(s.get("streak"), int) else None
        if self._key == "member_week_workouts":
            week = s.get("week") if isinstance(s.get("week"), dict) else {}
            return week.get("done") if isinstance(week.get("done"), int) else None
        if self._key == "member_weight":
            weight = s.get("weight") if isinstance(s.get("weight"), dict) else {}
            return weight.get("last") if isinstance(weight.get("last"), (int, float)) else None
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        row = self.coordinator.member(self._member_id) or {}
        s = self._summary or {}
        if self._key == "member_week_workouts":
            week = s.get("week") if isinstance(s.get("week"), dict) else {}
            return {"planned": week.get("planned"), "per_week_4w": s.get("perWeek")}
        if self._key == "member_weight":
            weight = s.get("weight") if isinstance(s.get("weight"), dict) else {}
            return {"date": weight.get("d"), "change": weight.get("delta"), "change_days": weight.get("days")}
        if self._key == "member_last_workout":
            return {
                "shares": s.get("shares"),
                "paused": row.get("paused"),
                "gym": (row.get("gym") or {}).get("name") if isinstance(row.get("gym"), dict) else None,
            }
        return {}
