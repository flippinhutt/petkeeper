"""Config and options flow for PetKeeper."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS, DOMAIN


class PetKeeperConfigFlow(ConfigFlow, domain=DOMAIN):
    """One-click setup; single instance is enforced by the manifest."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_create_entry(title="PetKeeper", data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PetKeeperOptionsFlow()


class PetKeeperOptionsFlow(OptionsFlow):
    """Due-soon window."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_DUE_SOON_DAYS: int(user_input[CONF_DUE_SOON_DAYS])}
            )
        schema = vol.Schema(
            {
                vol.Required(CONF_DUE_SOON_DAYS, default=DEFAULT_DUE_SOON_DAYS): NumberSelector(
                    NumberSelectorConfig(min=0, max=60, step=1, mode=NumberSelectorMode.BOX)
                )
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, self.config_entry.options),
        )
