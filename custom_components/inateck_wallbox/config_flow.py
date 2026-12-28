"""Set up the first read-only local adapter through HA's UI."""

from typing import Any

import probatio as p
from homeassistant.config_entries import ConfigEntryState, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import selector

from .cloud import CLOUD_ENABLED
from .const import (
    BACKEND_ESPHOME,
    BACKEND_ORIGIN,
    CONF_BACKEND,
    CONF_ENTITIES,
    CONF_ENTITY_BINDINGS,
    CONF_FALLBACK,
    CONF_MODE,
    CONF_RETAINED_FIELDS,
    CONF_SOURCE_DEVICE,
    DOMAIN,
    FIELDS,
    MODE_LOCAL,
    MODE_LOCAL_PREFERRED,
)
from .origin_flow import OriginOptionsFlow, OriginSteps
from .receiver_flow import ReceiverManagementSteps
from .source import (
    LocalSource,
    is_esphome_device,
    mapping_bindings,
    mapping_errors,
    source_entities,
    suggested_mapping,
)
from .source_policy_flow import settings_snapshot


class WallboxConfigFlow(
    ReceiverManagementSteps, OriginSteps, ConfigFlow, domain=DOMAIN
):
    VERSION = 1

    def __init__(self) -> None:
        self._source_device = ""
        self._name = "Inateck Wallbox"
        self._setup_mode = MODE_LOCAL_PREFERRED
        self._replace_source = False
        self._replacement_mapping: dict[str, str] | None = None
        self._replacement_bindings: dict[str, str] = {}
        self._local_mapping: dict[str, str] | None = None
        self._local_bindings: dict[str, str] = {}
        self._attach_local = False
        self._attachment_baseline = None
        self._management_baseline = None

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
        return self.async_show_menu(step_id="user", menu_options=["local", "cloud"])

    async def async_step_cloud(self, user_input=None):
        return await self.async_step_origin_login()

    def _abort_if_reconfigure_entry_removed(self):
        if self.source != "reconfigure":
            return
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            raise AbortFlow("entry_missing")
        if (
            self._management_baseline is not None
            and settings_snapshot(entry) != self._management_baseline
        ):
            raise AbortFlow("receiver_settings_changed")

    def _commit_receiver_change(self, entry, data, options=None):
        options = dict(entry.options) if options is None else options
        runtime = (
            getattr(entry, "runtime_data", None)
            if entry.state is ConfigEntryState.LOADED
            else None
        )
        if runtime is not None and runtime.request_reload is not None:
            changed = dict(entry.data) != data or dict(entry.options) != options
            result = self.async_update_and_abort(entry, data=data, options=options)
            if not changed:
                runtime.request_reload()
            return result
        return self.async_update_reload_and_abort(entry, data=data, options=options)

    async def async_step_local(self, user_input=None):
        self._abort_if_reconfigure_entry_removed()
        if user_input is None and not any(
            is_esphome_device(self.hass, device.id)
            for device in dr.async_get(self.hass).devices
        ):
            return self.async_show_form(
                step_id="local_waiting",
                data_schema=p.Schema({}),
                description_placeholders={
                    "setup_url": (
                        "https://github.com/zoid1988/ha-inateck-wallbox/"
                        "blob/main/docs/local-setup.md"
                    )
                },
            )
        errors = {}
        if user_input is not None:
            device = user_input[CONF_SOURCE_DEVICE]
            if not is_esphome_device(self.hass, device):
                errors["base"] = "invalid_source"
            else:
                self._source_device = device
                self._local_mapping = None
                self._local_bindings = {}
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
            data_schema=self.add_suggested_values_to_schema(
                p.Schema(
                    {
                        p.Required(CONF_SOURCE_DEVICE): selector.DeviceSelector(
                            {"filter": {"integration": "esphome"}}
                        ),
                        p.Optional(
                            CONF_NAME, default=self._name
                        ): selector.TextSelector(),
                    }
                ),
                {CONF_SOURCE_DEVICE: self._source_device}
                if self._source_device
                else {},
            ),
        )

    async def async_step_local_waiting(self, user_input=None):
        return await self.async_step_local()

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
        self._abort_if_reconfigure_entry_removed()
        errors = {}
        defaults = (
            self._local_mapping
            if self._local_mapping is not None
            else suggested_mapping(self.hass, self._source_device)
        )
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
                if self.source == "reconfigure" and self._attach_local:
                    self._local_mapping = dict(user_input)
                    self._local_bindings = mapping_bindings(self.hass, user_input)
                    return await self.async_step_attachment_review()
                if self.source == "reconfigure" and self._replace_source:
                    self._replacement_mapping = dict(user_input)
                    self._replacement_bindings = mapping_bindings(self.hass, user_input)
                    return await self.async_step_confirm_source_replacement()
                if self.source != "reconfigure":
                    self._local_mapping = dict(user_input)
                    self._local_bindings = mapping_bindings(self.hass, user_input)
                    return await self.async_step_local_review()
                return await self._finish_local_mapping(user_input)
        return self.async_show_form(
            step_id="entities", errors=errors, data_schema=self._schema(defaults)
        )

    def _checked_mapping_errors(self, mapping, bindings):
        errors = mapping_errors(
            self.hass, self._source_device, mapping, check_units=True
        )
        if errors:
            return errors
        current = mapping_bindings(self.hass, mapping)
        return {
            key: "mapping_missing"
            for key, binding in bindings.items()
            if current.get(key) != binding
        }

    def _local_preview(self, mapping, bindings):
        # LocalSource construction only reads HA state; subscriptions start
        # separately at runtime. Preview never opens a device/account transport.
        source = LocalSource(
            self.hass,
            self._source_device,
            dict(mapping),
            dict(bindings),
        )
        available = {key for key in mapping if source.available(key)}
        values = {
            "mapped_count": str(len(mapping)),
            "available_count": str(len(available)),
        }
        for field in FIELDS:
            if field.unit:
                value = source.value(field.key) if field.key in available else None
                if field.key == "reply_age" and field.key in available:
                    value = source.reply_age()
                values[field.key] = (
                    "—" if value is None else f"{value:.6g} {field.unit}"
                )
        ready = all(field.key in available for field in FIELDS if field.required)
        energy_problem = "energy_problem" in available and source.value(
            "energy_problem"
        )
        return values, ready, energy_problem

    async def async_step_local_review(self, user_input=None):
        if self.source == "reconfigure" or self._local_mapping is None:
            return self.async_abort(reason="source_missing")
        if error := self._source_device_error(self._source_device):
            return self.async_abort(
                reason="source_missing" if error == "invalid_source" else error
            )
        errors = self._checked_mapping_errors(self._local_mapping, self._local_bindings)
        if errors:
            return self.async_show_form(
                step_id="entities",
                errors=errors,
                data_schema=self._schema(self._local_mapping),
            )
        preview, ready, energy_problem = self._local_preview(
            self._local_mapping, self._local_bindings
        )
        step_id = (
            "local_review_waiting"
            if not ready
            else "local_review_energy_warning"
            if energy_problem
            else "local_review"
        )
        return self.async_show_menu(
            step_id=step_id,
            menu_options=["finish_local", "entities", "local", "local_review"],
            description_placeholders=preview,
        )

    async def async_step_local_review_waiting(self, user_input=None):
        return await self.async_step_local_review()

    async def async_step_local_review_energy_warning(self, user_input=None):
        return await self.async_step_local_review()

    async def async_step_finish_local(self, user_input=None):
        if self.source == "reconfigure" or self._local_mapping is None:
            return self.async_abort(reason="source_missing")
        if error := self._source_device_error(self._source_device):
            return self.async_abort(
                reason="source_missing" if error == "invalid_source" else error
            )
        errors = self._checked_mapping_errors(self._local_mapping, self._local_bindings)
        if errors:
            return self.async_show_form(
                step_id="entities",
                errors=errors,
                data_schema=self._schema(self._local_mapping),
            )
        return await self._finish_local_mapping(self._local_mapping)

    def _attachment_problem(self):
        self._abort_if_reconfigure_entry_removed()
        if (
            self.source != "reconfigure"
            or not self._attach_local
            or self._local_mapping is None
        ):
            return self.async_abort(reason="source_missing")
        if (
            settings_snapshot(self._get_reconfigure_entry())
            != self._attachment_baseline
        ):
            return self.async_abort(reason="attachment_changed")
        if reason := self._source_device_error(self._source_device):
            return self.async_abort(
                reason="source_missing" if reason == "invalid_source" else reason
            )
        errors = self._checked_mapping_errors(self._local_mapping, self._local_bindings)
        if errors:
            return self.async_show_form(
                step_id="entities",
                errors=errors,
                data_schema=self._schema(self._local_mapping),
            )
        return None

    async def async_step_attachment_review(self, user_input=None):
        if (problem := self._attachment_problem()) is not None:
            return problem
        return self.async_show_menu(
            step_id="attachment_review",
            menu_options=[
                "confirm_local_attachment",
                "entities",
                "local",
                "attachment_review",
            ],
            description_placeholders=self._local_preview(
                self._local_mapping, self._local_bindings
            )[0],
        )

    async def async_step_confirm_local_attachment(self, user_input=None):
        if (problem := self._attachment_problem()) is not None:
            return problem
        errors = {}
        if user_input is not None:
            if user_input.get("confirm") is True:
                return await self._finish_local_mapping(self._local_mapping)
            errors["base"] = "attachment_confirmation_required"
        return self.async_show_form(
            step_id="confirm_local_attachment",
            errors=errors,
            data_schema=p.Schema(
                {p.Required("confirm", default=False): selector.BooleanSelector()}
            ),
        )

    async def _finish_local_mapping(self, mapping):
        self._abort_if_reconfigure_entry_removed()
        # Another open flow can claim this receiver after our selection step.
        # Re-check immediately before creating/updating the saved assignment.
        if error := self._source_device_error(self._source_device):
            return self.async_abort(
                reason="source_missing" if error == "invalid_source" else error
            )
        data = {
            **(
                self._get_reconfigure_entry().data
                if self.source == "reconfigure"
                else {}
            ),
            CONF_BACKEND: BACKEND_ESPHOME,
            CONF_SOURCE_DEVICE: self._source_device,
            CONF_ENTITIES: dict(mapping),
            CONF_ENTITY_BINDINGS: mapping_bindings(self.hass, mapping),
        }
        data.pop(CONF_RETAINED_FIELDS, None)
        if self.source == "reconfigure":
            entry = self._get_reconfigure_entry()
            options = dict(entry.options)
            if entry.data.get(CONF_BACKEND) == BACKEND_ORIGIN:
                options.update(
                    {
                        CONF_MODE: MODE_LOCAL_PREFERRED,
                        CONF_FALLBACK: False,
                        CLOUD_ENABLED: False,
                    }
                )
            return self._commit_receiver_change(entry, data, options)
        return self.async_create_entry(
            title=self._name, data=data, options={CONF_MODE: self._setup_mode}
        )

    def _source_device_error(self, device):
        if not isinstance(device, str) or not is_esphome_device(self.hass, device):
            return "invalid_source"
        if any(
            entry.entry_id != self.context.get("entry_id")
            and entry.data.get(CONF_SOURCE_DEVICE) == device
            for entry in self._async_current_entries()
        ):
            return "already_configured"
        return None

    async def async_step_replace_source(self, user_input=None):
        self._abort_if_reconfigure_entry_removed()
        if self.source != "reconfigure" or not self._replace_source:
            return self.async_abort(reason="source_missing")
        errors = {}
        if user_input is not None:
            device = user_input.get(CONF_SOURCE_DEVICE)
            reason = self._source_device_error(device)
            if reason == "already_configured":
                return self.async_abort(reason=reason)
            if not reason and device == self._get_reconfigure_entry().data.get(
                CONF_SOURCE_DEVICE
            ):
                reason = "choose_different_source"
            if reason:
                errors["base"] = reason
            else:
                self._source_device = device
                self._replacement_mapping = None
                self._replacement_bindings = {}
                return await self.async_step_entities()
        return self.async_show_form(
            step_id="replace_source",
            errors=errors,
            data_schema=p.Schema(
                {
                    p.Required(CONF_SOURCE_DEVICE): selector.DeviceSelector(
                        {"filter": {"integration": "esphome"}}
                    )
                }
            ),
        )

    async def async_step_confirm_source_replacement(self, user_input=None):
        self._abort_if_reconfigure_entry_removed()
        if (
            self.source != "reconfigure"
            or not self._replace_source
            or self._replacement_mapping is None
        ):
            return self.async_abort(reason="source_missing")
        errors = {}
        if user_input is not None:
            if user_input.get("confirm") is not True:
                errors["base"] = "replacement_confirmation_required"
            else:
                reason = self._source_device_error(self._source_device)
                if reason == "already_configured":
                    return self.async_abort(reason=reason)
                if reason:
                    self._replacement_mapping = None
                    self._replacement_bindings = {}
                    return await self.async_step_replace_source(
                        {CONF_SOURCE_DEVICE: self._source_device}
                    )
                mapping = self._replacement_mapping
                errors = self._checked_mapping_errors(
                    mapping, self._replacement_bindings
                )
                if errors:
                    self._replacement_mapping = None
                    self._replacement_bindings = {}
                    return self.async_show_form(
                        step_id="entities",
                        errors=errors,
                        data_schema=self._schema(mapping),
                    )
                return await self._finish_local_mapping(mapping)
        return self.async_show_form(
            step_id="confirm_source_replacement",
            errors=errors,
            description_placeholders=self._local_preview(
                self._replacement_mapping, self._replacement_bindings
            )[0],
            data_schema=p.Schema(
                {p.Required("confirm", default=False): selector.BooleanSelector()}
            ),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        self._abort_if_reconfigure_entry_removed()
        entry = self._get_reconfigure_entry()
        self._name = entry.title
        if CONF_SOURCE_DEVICE not in entry.data:
            self._attach_local = entry.data.get(CONF_BACKEND) == BACKEND_ORIGIN
            if self._attach_local and self._attachment_baseline is None:
                self._attachment_baseline = settings_snapshot(entry)
            return await self.async_step_local(user_input)
        if self._management_baseline is None:
            self._management_baseline = settings_snapshot(entry)
        return await self.async_step_receiver_manage()
