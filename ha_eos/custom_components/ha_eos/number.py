"""The car's target charge level."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import EosConfigEntry, EosCoordinator
from .entity import EosEntity, add_when_present


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    add_when_present(coordinator, entry, lambda data: ["ev"] if data.get("ev") else [],
                     lambda _: async_add_entities([TargetSoc(coordinator)]))


class TargetSoc(EosEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_min_value = 10
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "ev_target_soc", "number")

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data.get("ev"))

    @property
    def native_value(self) -> float | None:
        return (self.coordinator.data.get("ev") or {}).get("target_soc")

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_command(self.coordinator.client.set_ev(target_soc=value))
