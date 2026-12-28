"""Manage local assignment lifecycle without deleting upstream ESPHome entities."""

import probatio as p
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import selector

from .cloud import CLOUD_ENABLED
from .const import (
    BACKEND_ORIGIN,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_FALLBACK,
    CONF_MODE,
    CONF_RETAINED_FIELDS,
    CONF_SOURCE_DEVICE,
    FIELDS_BY_KEY,
    MODE_CLOUD,
)
from .receiver_setup import BINDING
from .source import is_esphome_device


class ReceiverManagementSteps:
    def _managed_entry(self):
        if self.source != "reconfigure":
            raise AbortFlow("source_missing")
        self._abort_if_reconfigure_entry_removed()
        entry = self._get_reconfigure_entry()
        if CONF_SOURCE_DEVICE not in entry.data:
            raise AbortFlow("source_missing")
        return entry

    async def async_step_receiver_manage(self, user_input=None):
        entry = self._managed_entry()
        self._source_device = entry.data[CONF_SOURCE_DEVICE]
        return self.async_show_menu(
            step_id="receiver_manage",
            menu_options=[
                "edit_source",
                "replace_existing_source",
                "detach_local",
                "receiver_cancel",
            ],
        )

    async def async_step_edit_source(self, user_input=None):
        entry = self._managed_entry()
        self._source_device = entry.data[CONF_SOURCE_DEVICE]
        if not is_esphome_device(self.hass, self._source_device):
            self._replace_source = True
            return await self.async_step_replace_source(user_input)
        self._replace_source = False
        if user_input is None:
            mapping = entry.data.get(CONF_ENTITIES, {})
            return self.async_show_form(
                step_id="entities",
                data_schema=self._schema(mapping if isinstance(mapping, dict) else {}),
            )
        return await self.async_step_entities(user_input)

    async def async_step_replace_existing_source(self, user_input=None):
        self._managed_entry()
        self._replace_source = True
        return await self.async_step_replace_source(user_input)

    async def async_step_receiver_cancel(self, user_input=None):
        return self.async_abort(reason="receiver_management_cancelled")

    async def async_step_detach_local(self, user_input=None):
        entry = self._managed_entry()
        if not entry.data.get("origin"):
            return self.async_show_menu(
                step_id="detach_unavailable",
                menu_options=["receiver_manage", "receiver_cancel"],
            )
        errors = {}
        if user_input is not None:
            if user_input.get("confirm") is True:
                mapping = entry.data.get(CONF_ENTITIES, {})
                mapping = mapping if isinstance(mapping, dict) else {}
                kept = [
                    key
                    for key in (*FIELDS_BY_KEY, "local_status")
                    if key in mapping or key == "local_status"
                ]
                data = {
                    key: value
                    for key, value in entry.data.items()
                    if key
                    not in (
                        CONF_SOURCE_DEVICE,
                        CONF_ENTITIES,
                        CONF_ENTITY_BINDINGS,
                        BINDING,
                    )
                }
                data.update({CONF_BACKEND: BACKEND_ORIGIN, CONF_RETAINED_FIELDS: kept})
                options = {
                    **entry.options,
                    CONF_MODE: MODE_CLOUD,
                    CONF_FALLBACK: False,
                    CLOUD_ENABLED: False,
                }
                return self._commit_receiver_change(entry, data, options)
            errors["base"] = "detach_confirmation_required"
        return self.async_show_form(
            step_id="detach_local",
            errors=errors,
            data_schema=p.Schema(
                {p.Required("confirm", default=False): selector.BooleanSelector()}
            ),
        )

    async_step_detach_unavailable = async_step_detach_local
