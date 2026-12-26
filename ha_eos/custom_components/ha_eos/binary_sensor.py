"""One problem indicator: is EOS still planning?"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import EosConfigEntry, EosCoordinator
from .entity import EosEntity


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([ProblemSensor(entry.runtime_data)])


class ProblemSensor(EosEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "problem", "binary_sensor")

    def _cause(self) -> str | None:
        data = self.coordinator.data
        if not data["finished"]:
            return "setup_unfinished"
        if not data["eos"]["ok"]:
            return "eos_down"
        if data["last_run"] and not data["last_run"]["ok"]:
            return "run_failed"
        if data["control"]["reason"] == "stale":
            return "plan_stale"
        if data["control"]["applied"] is False or self.coordinator.execute_error:
            return "control_failed"
        return None

    @property
    def is_on(self) -> bool:
        return self._cause() is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {"cause": self._cause(),
                "detail": (data["last_run"] or {}).get("error") or data["control"]["error"]
                or self.coordinator.execute_error or data["eos"].get("error")}
