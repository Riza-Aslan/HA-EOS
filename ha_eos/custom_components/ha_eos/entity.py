"""Base for all HA-EOS entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EosCoordinator


class EosEntity(CoordinatorEntity[EosCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: EosCoordinator, key: str, platform: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{key}"
        self._attr_translation_key = key
        # Home Assistant would build the id from the translated name, so it would
        # differ between languages. A fixed id keeps examples and automations portable.
        slug = "".join(c if c.isalnum() else "_" for c in key.lower())
        self.entity_id = f"{platform}.{DOMAIN}_{slug}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, DOMAIN)},
            name="HA-EOS",
            manufacturer="Akkudoktor-EOS",
            model="Energy Optimization System",
            sw_version=(coordinator.data.get("eos") or {}).get("version"),
            entry_type=DeviceEntryType.SERVICE,
        )


def add_when_present(coordinator: EosCoordinator, entry, present, build) -> None:
    """Add entities once the add-on reports what they need (a car, a battery plan)."""
    added: set[str] = set()

    def check() -> None:
        new = [key for key in present(coordinator.data or {}) if key not in added]
        if new:
            added.update(new)
            build(new)

    entry.async_on_unload(coordinator.async_add_listener(check))
    check()
