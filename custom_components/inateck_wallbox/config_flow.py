"""Set up the first read-only local adapter through HA's UI."""

from typing import Any

import probatio as p
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import selector

from .const import (
    BACKEND_ESPHOME,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_SOURCE_DEVICE,
    DOMAIN,
    FIELDS,
)
from .origin_flow import OriginOptionsFlow, OriginSteps
from .source import (
    is_esphome_device,
    mapping_bindings,
    source_entities,
    suggested_mapping,
    valid_mapping,
)


class WallboxConfigFlow(OriginSteps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._source_device = ""
        self._name = "Inateck Wallbox"

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OriginOptionsFlow()

    async def async_step_reauth(self, entry_data):
        if not self._get_reauth_entry().data.get("origin"):
            return self.async_abort(reason="origin_not_configured")
        return await self.async_step_origin_login()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}
        if user_input is None and not any(
            is_esphome_device(self.hass, device.id)
            for device in dr.async_get(self.hass).devices.values()
        ):
            return self.async_abort(reason="no_sources")
        if user_input is not None:
            device = user_input[CONF_SOURCE_DEVICE]
            if not is_esphome_device(self.hass, device):
                errors["base"] = "invalid_source"
            else:
                self._source_device = device
                self._name = (
                    user_input.get(CONF_NAME, "Inateck Wallbox").strip()
                    or "Inateck Wallbox"
                )
                await self.async_set_unique_id("esphome_" + device)
                self._abort_if_unique_id_configured()
                return await self.async_step_entities()
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=p.Schema(
                {
                    p.Required(CONF_SOURCE_DEVICE): selector.DeviceSelector(
                        {"filter": {"integration": "esphome"}}
                    ),
                    p.Optional(
                        CONF_NAME, default="Inateck Wallbox"
                    ): selector.TextSelector(),
                }
            ),
        )

    def _schema(self, defaults: dict) -> p.Schema:
        fields = {}
        for field in FIELDS:
            marker = p.Required if field.required else p.Optional
            key = marker(field.key)
            fields[key] = selector.EntitySelector(
                {
                    "filter": {"domain": field.domain},
                    "include_entities": source_entities(
                        self.hass, self._source_device, field.domain
                    ),
                }
            )
        return self.add_suggested_values_to_schema(p.Schema(fields), defaults)

    async def async_step_entities(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}
        defaults = suggested_mapping(self.hass, self._source_device)
        if user_input is not None:
            user_input = {
                key: value for key, value in user_input.items() if value is not None
            }
            if not valid_mapping(self.hass, self._source_device, user_input):
                errors["base"] = "invalid_entities"
                defaults.update(
                    {
                        key: value
                        for key, value in user_input.items()
                        if isinstance(value, str)
                    }
                )
            else:
                data = {
                    CONF_BACKEND: BACKEND_ESPHOME,
                    CONF_SOURCE_DEVICE: self._source_device,
                    CONF_ENTITIES: dict(user_input),
                    CONF_ENTITY_BINDINGS: mapping_bindings(self.hass, user_input),
                }
                if self.source == "reconfigure":
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data_updates=data
                    )
                return self.async_create_entry(title=self._name, data=data)
        return self.async_show_form(
            step_id="entities", errors=errors, data_schema=self._schema(defaults)
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        self._source_device = entry.data[CONF_SOURCE_DEVICE]
        self._name = entry.title
        if not is_esphome_device(self.hass, self._source_device):
            return self.async_abort(reason="source_missing")
        if user_input is None:
            return self.async_show_form(
                step_id="entities", data_schema=self._schema(entry.data[CONF_ENTITIES])
            )
        return await self.async_step_entities(user_input)
