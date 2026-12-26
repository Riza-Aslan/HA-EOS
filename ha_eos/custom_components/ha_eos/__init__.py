"""HA-EOS: the Home Assistant side of the HA-EOS add-on.

The add-on runs Akkudoktor-EOS and plans. This integration shows the plan as
entities and, if the user wants it, turns the plan into actions.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.loader import async_get_integration

from .api import EosAddonClient
from .const import CONF_TOKEN, CONF_URL, DOMAIN
from .coordinator import EosConfigEntry, EosCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SELECT,
             Platform.SENSOR, Platform.TIME]


async def async_setup_entry(hass: HomeAssistant, entry: EosConfigEntry) -> bool:
    integration = await async_get_integration(hass, DOMAIN)
    client = EosAddonClient(async_get_clientsession(hass), entry.data[CONF_URL],
                            entry.data[CONF_TOKEN], str(integration.version))
    coordinator = EosCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EosConfigEntry) -> bool:
    ir.async_delete_issue(hass, DOMAIN, "restart_required")
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
