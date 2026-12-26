"""Diagnostics download: what the add-on reports, without the token."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_URL
from .coordinator import EosConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EosConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = dict(coordinator.data or {})
    if data.get("plan"):
        # The hourly rows are long and say nothing about a fault.
        data["plan"] = {**data["plan"], "forecast": len(data["plan"].get("forecast") or [])}
    return {
        "url": entry.data[CONF_URL],
        "source": entry.source,
        "state": data,
        "triggered": coordinator.executed,
        "trigger_error": coordinator.execute_error,
    }
