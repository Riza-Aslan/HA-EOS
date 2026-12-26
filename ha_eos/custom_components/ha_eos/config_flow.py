"""Setup: found through the add-on, or by hand with address and token."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .api import EosAddonAuthError, EosAddonClient, EosAddonError
from .const import CONF_TOKEN, CONF_URL, DOMAIN

TITLE = "HA-EOS"


class EosConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._found: dict[str, str] = {}

    async def _problem(self, url: str, token: str) -> str | None:
        client = EosAddonClient(async_get_clientsession(self.hass), url, token, "setup")
        try:
            await client.state()
        except EosAddonAuthError:
            return "invalid_auth"
        except EosAddonError:
            return "cannot_connect"
        return None

    async def async_step_hassio(self, discovery_info: HassioServiceInfo) -> ConfigFlowResult:
        """The add-on announced itself through the Supervisor."""
        config = discovery_info.config
        self._found = {CONF_URL: f"http://{config['host']}:{config['port']}",
                       CONF_TOKEN: config["token"]}
        # One add-on, one entry. A new announcement (new token after a reinstall)
        # updates the existing entry instead of offering a second one.
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured(updates=self._found)
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            problem = await self._problem(self._found[CONF_URL], self._found[CONF_TOKEN])
            if problem is None:
                return self.async_create_entry(title=TITLE, data=self._found)
            errors["base"] = problem
        self._set_confirm_only()
        return self.async_show_form(step_id="hassio_confirm", errors=errors)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """By hand, for HA-EOS running outside of the add-on."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = user_input[CONF_URL].strip().rstrip("/")
            problem = await self._problem(url, user_input[CONF_TOKEN].strip())
            if problem is None:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=TITLE, data={CONF_URL: url, CONF_TOKEN: user_input[CONF_TOKEN].strip()})
            errors["base"] = problem
        schema = vol.Schema({vol.Required(CONF_URL): str, vol.Required(CONF_TOKEN): str})
        return self.async_show_form(
            step_id="user", errors=errors,
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}))

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            problem = await self._problem(entry.data[CONF_URL], token)
            if problem is None:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: token})
            errors["base"] = problem
        return self.async_show_form(step_id="reauth_confirm", errors=errors,
                                    data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}))
