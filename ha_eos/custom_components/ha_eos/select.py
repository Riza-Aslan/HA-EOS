"""How far the control may go: show only, dry run, active."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import STAGES
from .coordinator import EosConfigEntry, EosCoordinator
from .entity import EosEntity


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([StageSelect(entry.runtime_data)])


class StageSelect(EosEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(STAGES)

    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "control_stage", "select")

    @property
    def available(self) -> bool:
        # Without the "Control" step in the add-on there is nothing to switch.
        return super().available and self.coordinator.data["control"]["route"] != "none"

    @property
    def current_option(self) -> str | None:
        return self.coordinator.data["control"]["stage"]

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_command(self.coordinator.client.set_stage(option))
