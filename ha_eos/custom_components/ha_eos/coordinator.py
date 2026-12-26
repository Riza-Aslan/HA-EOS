"""Polls the add-on and carries out battery actions chosen as Home Assistant entities."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EosAddonAuthError, EosAddonClient, EosAddonError
from .const import DOMAIN, FALLBACK_AFTER, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

# How each kind of entity is "run".
RUN = {
    "script": ("script", "turn_on"), "scene": ("scene", "turn_on"),
    "button": ("button", "press"), "input_button": ("input_button", "press"),
    "automation": ("automation", "trigger"),
    "switch": ("switch", "turn_on"), "input_boolean": ("input_boolean", "turn_on"),
}
# Switches stay on, so the ones of the other actions are turned off first.
LATCHING = ("switch", "input_boolean")

type EosConfigEntry = ConfigEntry[EosCoordinator]


class EosCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    config_entry: EosConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EosConfigEntry, client: EosAddonClient) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=SCAN_INTERVAL)
        self.client = client
        self.executed: str | None = None       # the action last carried out here
        self.executed_at: datetime | None = None
        self.execute_error: str | None = None
        self._last_answer: datetime | None = None
        self._entities: dict[str, str] = {}    # action -> entity, as long as we are in charge

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.client.state()
        except EosAddonAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EosAddonError as err:
            await self._fall_back()
            raise UpdateFailed(str(err)) from err
        self._last_answer = dt_util.utcnow()
        await self._follow(data["control"])
        self._restart_issue(bool(data.get("update_pending")))
        return data

    async def _follow(self, control: dict[str, Any]) -> None:
        """Carry out the action, if the user chose Home Assistant entities for it."""
        ours = control["route"] == "ha" and control["stage"] == "active"
        if not ours:
            if self._entities and self.executed not in (None, "normal"):
                # Control was switched off while the battery was held: let it go.
                await self._execute("normal")
            self._entities, self.executed = {}, None
            return
        self._entities = control.get("entities") or {}
        if control["action"] != self.executed:
            await self._execute(control["action"])

    async def _fall_back(self) -> None:
        """The add-on is gone. After a while the battery returns to normal operation."""
        if not self._entities or self.executed in (None, "normal") or self._last_answer is None:
            return
        if dt_util.utcnow() - self._last_answer >= FALLBACK_AFTER:
            _LOGGER.warning("HA-EOS add-on silent for %s, battery back to normal operation",
                            FALLBACK_AFTER)
            await self._execute("normal")

    async def _execute(self, action: str) -> None:
        entity_id = self._entities.get(action)
        if entity_id is None:
            return
        domain = entity_id.split(".")[0]
        if domain not in RUN:
            self.execute_error = f"{entity_id} cannot be triggered"
            return
        try:
            others = [other for key, other in self._entities.items()
                      if key != action and other != entity_id and other.split(".")[0] in LATCHING]
            for other in others:
                await self.hass.services.async_call(
                    other.split(".")[0], "turn_off", {ATTR_ENTITY_ID: other}, blocking=True)
            await self.hass.services.async_call(
                *RUN[domain], {ATTR_ENTITY_ID: entity_id}, blocking=True)
        except HomeAssistantError as err:
            # Not remembered as executed, so the next poll tries again.
            self.execute_error = str(err)
            _LOGGER.error("Could not trigger %s for the battery action %s: %s",
                          entity_id, action, err)
            return
        self.executed, self.executed_at, self.execute_error = action, dt_util.utcnow(), None
        _LOGGER.info("Battery action %s: triggered %s", action, entity_id)

    def _restart_issue(self, pending: bool) -> None:
        """The add-on brought a newer integration; it runs after a restart."""
        if pending:
            ir.async_create_issue(
                self.hass, DOMAIN, "restart_required", is_fixable=False, is_persistent=False,
                severity=ir.IssueSeverity.WARNING, translation_key="restart_required")
        else:
            ir.async_delete_issue(self.hass, DOMAIN, "restart_required")

    # ------------------------------------------------------------- helpers

    def device(self, device_id: str) -> dict[str, Any] | None:
        plan = (self.data or {}).get("plan") or {}
        return next((d for d in plan.get("devices", []) if d["id"] == device_id), None)

    async def async_command(self, call: Any) -> None:
        """Run a call to the add-on, turn its errors into ones the UI shows."""
        try:
            await call
        except EosAddonError as err:
            raise HomeAssistantError(str(err)) from err
        # Not async_request_refresh: that one is debounced, and a second change
        # right after the first would show the old value for a while.
        await self.async_refresh()
