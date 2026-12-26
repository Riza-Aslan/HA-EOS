"""Sensors: what EOS wants per device, the battery action, key figures of the plan."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import ACTIONS, MODES
from .coordinator import EosConfigEntry, EosCoordinator
from .entity import EosEntity, add_when_present

# key in the plan totals -> (translation key, is money)
TOTALS = {
    "pv_kwh": ("plan_pv", False), "load_kwh": ("plan_load", False),
    "grid_import_kwh": ("plan_grid_import", False), "grid_export_kwh": ("plan_grid_export", False),
    "costs": ("plan_costs", True), "revenue": ("plan_revenue", True),
}


def _time(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value) if value else None


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    async_add_entities([ActionSensor(coordinator), LastPlanSensor(coordinator),
                        *(TotalSensor(coordinator, key) for key in TOTALS)])
    add_when_present(
        coordinator, entry,
        lambda data: [d["id"] for d in (data.get("plan") or {}).get("devices", [])],
        lambda ids: async_add_entities(ModeSensor(coordinator, device_id) for device_id in ids))


class ModeSensor(EosEntity, SensorEntity):
    """What EOS wants from one device right now."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: EosCoordinator, device_id: str) -> None:
        kind = coordinator.device(device_id)["kind"]
        super().__init__(coordinator, f"{device_id}_mode", "sensor")
        self._device_id = device_id
        # Battery and car get their own names; anything else is named by its id.
        self._attr_translation_key = f"{kind}_mode" if kind != "other" else "device_mode"
        self._attr_translation_placeholders = {"device": device_id}
        self._attr_options = list(MODES)
        # The id (sensor.ha_eos_battery1_mode) is the one the add-on used for its
        # plain state before, so existing automations keep working.

    @property
    def native_value(self) -> str | None:
        mode = (self.coordinator.device(self._device_id) or {}).get("mode")
        return mode if mode in MODES else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        device = self.coordinator.device(self._device_id) or {}
        return {"factor": device.get("factor"), "since": device.get("since"),
                "next_mode": device.get("next_mode"), "next_change": device.get("next_change")}


class ActionSensor(EosEntity, SensorEntity):
    """The plan for the battery, reduced to what a battery can be told to do."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(ACTIONS)

    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "battery_action", "sensor")

    @property
    def native_value(self) -> str | None:
        action = self.coordinator.data["control"]["action"]
        return action if action in ACTIONS else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        control, coordinator = self.coordinator.data["control"], self.coordinator
        return {
            "eos_mode": control["mode"], "reason": control["reason"], "since": control["since"],
            "route": control["route"], "stage": control["stage"],
            "applied": control["applied"], "error": control["error"] or coordinator.execute_error,
            "triggered": coordinator.executed,
            "triggered_at": coordinator.executed_at.isoformat() if coordinator.executed_at else None,
        }


class LastPlanSensor(EosEntity, SensorEntity):
    """When EOS last planned. Carries the hourly forecast for charts."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # A row per hour: fine for a chart card, too much for the database.
    _unrecorded_attributes = frozenset({"forecast"})

    def __init__(self, coordinator: EosCoordinator) -> None:
        super().__init__(coordinator, "last_plan", "sensor")

    @property
    def native_value(self) -> datetime | None:
        return _time((self.coordinator.data.get("plan") or {}).get("at"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        plan = self.coordinator.data.get("plan") or {}
        return {"valid_until": plan.get("valid_until"), "forecast": plan.get("forecast") or []}


class TotalSensor(EosEntity, SensorEntity):
    """A sum over the planning horizon. A forecast, so no long-term statistics."""

    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: EosCoordinator, key: str) -> None:
        name, money = TOTALS[key]
        super().__init__(coordinator, name, "sensor")
        self._key = key
        if money:
            self._attr_native_unit_of_measurement = coordinator.data.get("currency")
            self._attr_suggested_display_precision = 2
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    @property
    def native_value(self) -> float | None:
        return ((self.coordinator.data.get("plan") or {}).get("totals") or {}).get(self._key)
