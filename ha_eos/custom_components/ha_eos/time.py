"""When the car has to be ready."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import EosConfigEntry, EosCoordinator
from .entity import EosEntity, add_when_present


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    add_when_present(coordinator, entry, lambda data: ["ev"] if data.get("ev") else [],
                     lambda _: async_add_entities([ReadyBy(coordinator)]))


class ReadyBy(EosEntity, TimeEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "ev_ready_by", "time")

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data.get("ev"))

    @property
    def native_value(self) -> time | None:
        value = (self.coordinator.data.get("ev") or {}).get("ready_by")
        return time.fromisoformat(value) if value else None

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_command(
            self.coordinator.client.set_ev(ready_by=value.strftime("%H:%M")))
