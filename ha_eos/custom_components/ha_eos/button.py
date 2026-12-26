"""A button to have EOS plan right now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import EosConfigEntry, EosCoordinator
from .entity import EosEntity


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([ReplanButton(entry.runtime_data)])


class ReplanButton(EosEntity, ButtonEntity):
    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "replan", "button")

    async def async_press(self) -> None:
        await self.coordinator.async_command(self.coordinator.client.replan())
