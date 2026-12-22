from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode, RestoreNumber
from homeassistant.const import EntityCategory, UnitOfMass, UnitOfTime
from homeassistant.exceptions import HomeAssistantError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import logic
from .api import OpenGymError
from .const import DOMAIN
from .coordinator import OpenGymDataCoordinator
from .device_info import open_gym_device_info, suggested_entity_id

DEFAULT_REST = 90


async def async_setup_entry(
    hass: HomeAssistant,
    entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: OpenGymDataCoordinator = entry.runtime_data.coordinator
    async_add_entities([
        RestDurationNumber(coordinator, entry),
        GoalWeightNumber(coordinator, entry),
        WeeklyGoalNumber(coordinator, entry),
    ])


class RestDurationNumber(CoordinatorEntity[OpenGymDataCoordinator], RestoreNumber):
    _attr_has_entity_name = True
    _attr_translation_key = "rest_duration"
    _attr_icon = "mdi:timer-cog-outline"
    _attr_native_min_value = 15
    _attr_native_max_value = 600
    _attr_native_step = 15
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_mode = NumberMode.SLIDER
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_rest_duration"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "number", self._attr_translation_key)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        last = await self.async_get_last_number_data()
        if (
            last is not None
            and last.native_value
            and last_state is not None
            and last_state.attributes.get("source") == "home_assistant"
        ):
            self.coordinator.rest_override = int(last.native_value)
            self.coordinator.async_update_listeners()

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return {"source": "home_assistant" if self.coordinator.rest_override else "opengym"}

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float:
        value = self.coordinator.rest_default_seconds()
        return float(value) if value else float(DEFAULT_REST)

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.rest_override = int(value)
        self.coordinator.async_update_listeners()


class GoalWeightNumber(CoordinatorEntity[OpenGymDataCoordinator], NumberEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "goal_weight_setting"
    _attr_icon = "mdi:flag-checkered"
    _attr_device_class = NumberDeviceClass.WEIGHT
    _attr_native_min_value = 0
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_goal_weight_setting"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "number", self._attr_translation_key)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.data is not None

    @property
    def native_max_value(self) -> float:
        return 880 if self.native_unit_of_measurement == UnitOfMass.POUNDS else 400

    @property
    def native_unit_of_measurement(self) -> str:
        state = self.coordinator.data
        return UnitOfMass.POUNDS if state and state.unit == "lb" else UnitOfMass.KILOGRAMS

    @property
    def native_value(self) -> float:
        state = self.coordinator.data
        return (state.goal_weight() if state else None) or 0.0

    async def async_set_native_value(self, value: float) -> None:
        if value and value < 20:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="goal_weight_range")
        try:
            await self._entry.runtime_data.async_mutate_state(
                lambda doc: logic.set_goal_weight(doc, value or None)
            )
        except OpenGymError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"error": str(err)[:200]},
            ) from err


class WeeklyGoalNumber(CoordinatorEntity[OpenGymDataCoordinator], RestoreNumber):
    _attr_has_entity_name = True
    _attr_translation_key = "weekly_goal_setting"
    _attr_icon = "mdi:bullseye-arrow"
    _attr_native_min_value = 0
    _attr_native_max_value = 14
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_weekly_goal_setting"
        self._attr_device_info = open_gym_device_info(entry)
        self.entity_id = suggested_entity_id(entry, "number", self._attr_translation_key)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        last = await self.async_get_last_number_data()
        if (
            last is not None and last.native_value
            and last_state is not None
            and last_state.attributes.get("source") == "home_assistant"
        ):
            self.coordinator.weekly_goal_override = int(last.native_value)
            self.coordinator.async_update_listeners()

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float:
        from homeassistant.util import dt as dt_util

        return float(self.coordinator.weekly_goal(dt_util.now().date()) or 0)

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return {"source": "home_assistant" if self.coordinator.weekly_goal_override else "plan"}

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.weekly_goal_override = int(value) or None
        self.coordinator.async_update_listeners()
