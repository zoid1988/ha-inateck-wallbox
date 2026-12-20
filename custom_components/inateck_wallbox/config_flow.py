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
    BACKEND_ORIGIN,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_MODE,
    CONF_SOURCE_DEVICE,
    DOMAIN,
    FIELDS,
    MODE_LOCAL,
    MODE_LOCAL_PREFERRED,
)
from .origin_flow import OriginOptionsFlow, OriginSteps
from .source import (
    is_esphome_device,
    mapping_bindings,
    mapping_errors,
    source_entities,
    suggested_mapping,
)


class WallboxConfigFlow(OriginSteps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._source_device = ""
        self._name = "Inateck Wallbox"
        self._setup_mode = MODE_LOCAL_PREFERRED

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
        # Accept the previous programmatic local setup input as well.
        if user_input is not None and CONF_SOURCE_DEVICE in user_input:
            self._setup_mode = MODE_LOCAL
            return await self.async_step_local(user_input)
        choices = ["cloud"]
        if any(
            is_esphome_device(self.hass, d.id)
            for d in dr.async_get(self.hass).devices.values()
        ):
            choices.insert(0, "local")
        return self.async_show_menu(step_id="user", menu_options=choices)

    async def async_step_cloud(self, user_input=None):
        return await self.async_step_origin_login()

    async def async_step_local(self, user_input=None):
        errors = {}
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
                if any(
                    e.entry_id != self.context.get("entry_id")
                    and e.data.get(CONF_SOURCE_DEVICE) == device
                    for e in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
                if self.source != "reconfigure":
                    await self.async_set_unique_id("esphome_" + device)
                    self._abort_if_unique_id_configured()
                return await self.async_step_entities()
        return self.async_show_form(
            step_id="local",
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
            errors = mapping_errors(
                self.hass, self._source_device, user_input, check_units=True
            )
            if errors:
                # Preserve exactly the user's selection, including cleared
                # optional fields; suggestions must not reappear after an error.
                defaults = {
                    key: value
                    for key, value in user_input.items()
                    if isinstance(value, str)
                }
            else:
                data = {
                    **(
                        self._get_reconfigure_entry().data
                        if self.source == "reconfigure"
                        else {}
                    ),
                    CONF_BACKEND: BACKEND_ESPHOME,
                    CONF_SOURCE_DEVICE: self._source_device,
                    CONF_ENTITIES: dict(user_input),
                    CONF_ENTITY_BINDINGS: mapping_bindings(self.hass, user_input),
                }
                if self.source == "reconfigure":
                    entry = self._get_reconfigure_entry()
                    if entry.data.get(CONF_BACKEND) == BACKEND_ORIGIN:
                        self.hass.config_entries.async_update_entry(
                            entry,
                            options={**entry.options, CONF_MODE: MODE_LOCAL_PREFERRED},
                        )
                    return self.async_update_reload_and_abort(entry, data_updates=data)
                return self.async_create_entry(
                    title=self._name, data=data, options={CONF_MODE: self._setup_mode}
                )
        return self.async_show_form(
            step_id="entities", errors=errors, data_schema=self._schema(defaults)
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        if CONF_SOURCE_DEVICE not in entry.data:
            self._name = entry.title
            return await self.async_step_local(user_input)
        self._source_device = entry.data[CONF_SOURCE_DEVICE]
        self._name = entry.title
        if not is_esphome_device(self.hass, self._source_device):
            return self.async_abort(reason="source_missing")
        if user_input is None:
            return self.async_show_form(
                step_id="entities", data_schema=self._schema(entry.data[CONF_ENTITIES])
            )
        return await self.async_step_entities(user_input)
