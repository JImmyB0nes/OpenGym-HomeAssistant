"""Binary sensor platform for the openGym integration."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import logic
from .const import MUSCLES, RECOVERY_DAYS
from .device_info import (
    member_device_info,
    open_gym_device_info,
    prune_entities,
    suggested_entity_id,
    suggested_member_entity_id,
)
from .coordinator import OpenGymDataCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up openGym binary sensors."""
    coordinator: OpenGymDataCoordinator = entry.runtime_data.coordinator
    entities: list[BinarySensorEntity] = [
        RestDaySensor(coordinator, entry),
        WorkedOutTodaySensor(coordinator, entry),
        WorkedOutThisWeekSensor(coordinator, entry),
        DayDoneSensor(coordinator, entry),
        NudgePendingSensor(coordinator, entry),
    ]
    # openGym only shares presence with admins: without admin rights the
    # sensor could never be anything but unavailable, so it is not created.
    if coordinator.is_admin:
        entities.append(ActiveWorkoutSensor(coordinator, entry))
    elif coordinator.is_admin is False:
        prune_entities(hass, entry, "binary_sensor", ("active_workout",))
    entities += [
        MuscleRecoverySensor(coordinator, entry, muscle)
        for muscle in MUSCLES
    ]
    async_add_entities(entities)

    if coordinator.is_admin is False and (
        coordinator.watch_supported is False or (coordinator.watch_supported and not coordinator.watch_links)
    ):
        # no live presence and no watch: these come back by themselves once possible
        prune_entities(hass, entry, "binary_sensor", ("training_now",))
    # (0.13) "training now": live presence (admin) or a paired watch
    session_added = False
    known_members: set[str] = set()

    @callback
    def _add_dynamic() -> None:
        nonlocal session_added
        new: list[BinarySensorEntity] = []
        if not session_added and coordinator.session_trackable:
            session_added = True
            new.append(TrainingNowSensor(coordinator, entry))
        for row in coordinator.members:
            member_id = str(row["member"]["id"])
            if member_id not in known_members:
                known_members.add(member_id)
                new.append(MemberInactiveSensor(coordinator, entry, row))
        if new:
            async_add_entities(new)

    _add_dynamic()
    entry.async_on_unload(coordinator.async_add_listener(_add_dynamic))


class RestDaySensor(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """On when no session is planned for today."""

    _attr_has_entity_name = True
    _attr_translation_key = "rest_day"
    _attr_icon = "mdi:couch"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_rest_day"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "binary_sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        if state is None:
            return None
        return state.routine_for(dt_util.now().date()) is None


class ActiveWorkoutSensor(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """On while a workout is running right now (live presence).

    openGym only exposes live presence through the admin endpoint; without
    admin rights the sensor is not created.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "active_workout"
    _attr_icon = "mdi:dumbbell"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_active_workout"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "binary_sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def is_on(self) -> bool | None:
        if not self.available:
            return None
        return self.coordinator.presence is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        presence = self.coordinator.presence or {}
        state = self.coordinator.data
        attrs: dict[str, Any] = {
            "rest_default": self.coordinator.rest_default_seconds() if state else None,
            "rest_timer_ends": (
                self.coordinator.rest_timer_end.isoformat()
                if self.coordinator.rest_timer_end
                else None
            ),
        }
        if not presence:
            return attrs
        progress = logic.presence_progress(presence)
        return {
            **attrs,
            "name": presence.get("name"),
            # kept from 0.9: "x/y" strings
            "exercise": f"{(presence.get('exIdx') or 0) + 1}/{presence.get('exTotal') or 0}",
            "sets": f"{presence.get('setsDone') or 0}/{presence.get('setsTotal') or 0}",
            **progress,
            "started_at": _iso_ms(presence.get("startedAt")),
            "updated_at": _iso_ms(presence.get("updatedAt")),
        }


class _WorkedOutSensor(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """Base for "did we train" sensors."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:dumbbell"

    def __init__(self, coordinator, entry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "binary_sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success


class WorkedOutTodaySensor(_WorkedOutSensor):
    """On when a workout was logged today."""

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "worked_out_today")

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        if state is None:
            return None
        day = state.last_workout_day()
        return day == dt_util.now().date() if day else False


class WorkedOutThisWeekSensor(_WorkedOutSensor):
    """On when any workout happened in the last 7 days."""

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "worked_out_this_week")

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        if state is None:
            return None
        day = state.last_workout_day()
        if not day:
            return False
        return (dt_util.now().date() - day).days < 7


class MuscleRecoverySensor(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """On while a muscle group is still in its recovery window."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:sleep"

    def __init__(self, coordinator, entry, muscle: str) -> None:
        super().__init__(coordinator)
        self._muscle = muscle
        self._attr_translation_key = f"muscle_{muscle.replace('-', '_')}_recovering"
        self._attr_unique_id = f"{entry.entry_id}_muscle_{muscle}_recovering"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "binary_sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        if state is None:
            return None
        days = state.muscle_days(dt_util.now().date()).get(self._muscle)
        if days is None:
            return None
        return 0 <= days <= RECOVERY_DAYS


def _iso_ms(value: Any) -> str | None:
    """openGym presence times are epoch milliseconds."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat()


class _NudgeBase(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """Today's standing from GET /api/nudge-check (the app's own nudge rule)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "binary_sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return (
            self.coordinator.last_update_success
            and bool(self.coordinator.nudge_supported)
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nudge = self.coordinator.nudge or {}
        return {"date": nudge.get("date"), "rev": nudge.get("rev")}


class DayDoneSensor(_NudgeBase):
    """On once today has a workout or a day note (sick, travel...)."""

    _attr_icon = "mdi:check-decagram"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "day_done")

    @property
    def is_on(self) -> bool | None:
        nudge = self.coordinator.nudge
        return bool(nudge.get("done")) if nudge else None


class NudgePendingSensor(_NudgeBase):
    """On while openGym's nudge rule would still remind you today."""

    _attr_icon = "mdi:bell-ring"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "nudge_pending")

    @property
    def is_on(self) -> bool | None:
        nudge = self.coordinator.nudge
        return bool(nudge.get("nudge")) if nudge else None


class TrainingNowSensor(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """On while a session runs: live presence (admin), else recent watch events."""

    _attr_has_entity_name = True
    _attr_translation_key = "training_now"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:weight-lifter"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_training_now"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "binary_sensor", self._attr_translation_key)

    @property
    def available(self) -> bool:
        # admin rights gone / watch unpaired: unavailable now, removed at the next start
        return self.coordinator.last_update_success and self.coordinator.session_trackable

    @property
    def is_on(self) -> bool:
        return self.coordinator.session is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        session = self.coordinator.session or {}
        return {
            "source": session.get("source"),
            "name": session.get("name"),
            "started_at": session["started_at"].isoformat() if session.get("started_at") else None,
        }


class MemberInactiveSensor(CoordinatorEntity[OpenGymDataCoordinator], BinarySensorEntity):
    """Trainer view: on when the member trained nothing for the inactive window."""

    _attr_has_entity_name = True
    _attr_translation_key = "member_inactive"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:account-clock"

    def __init__(self, coordinator, entry, row: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._member_id = str(row["member"]["id"])
        name = row["member"].get("name")
        self._attr_unique_id = f"{entry.entry_id}_member_{self._member_id}_member_inactive"
        self._attr_device_info = member_device_info(entry, self._member_id, name)
        self.entity_id = suggested_member_entity_id(entry, "binary_sensor", name, "member_inactive")

    @property
    def _flags(self) -> list[dict[str, Any]]:
        row = self.coordinator.member(self._member_id) or {}
        summary = row.get("summary") if isinstance(row.get("summary"), dict) else {}
        return [f for f in summary.get("flags") or [] if isinstance(f, dict)]

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.member(self._member_id) is not None

    @property
    def is_on(self) -> bool:
        return any(f.get("kind") == "inactive" for f in self._flags)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        flags = self._flags
        return {
            "flags": [f.get("kind") for f in flags],
            "missed_days": next((f.get("n") for f in flags if f.get("kind") == "missed"), 0),
            "records_this_week": next((f.get("n") for f in flags if f.get("kind") == "pr"), 0),
            "pending_suggestions": next((f.get("n") for f in flags if f.get("kind") == "pending"), 0),
        }
