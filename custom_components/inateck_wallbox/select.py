"""Reported supported limit choices; no optimistic setting or default amperage."""

from homeassistant.components.select import SelectEntity

from .control_entity import ControlEntity, register_when_supported


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.control is not None:
        register_when_supported(
            entry, async_add_entities, lambda: [CurrentLimit(entry)]
        )


class CurrentLimit(ControlEntity, SelectEntity):
    def __init__(self, entry):
        super().__init__(entry, "control_current")
        self._attr_icon = "mdi:current-ac"

    @property
    def options(self):
        return [f"{v} A" for v in self._control.options]

    @property
    def current_option(self):
        source = self._entry.runtime_data.source
        if not source.available("current_limit"):
            return None
        value = source.value("current_limit")
        return next((f"{v} A" for v in self._control.options if value == v), None)

    async def async_select_option(self, option):
        if option not in self.options:
            from homeassistant.exceptions import HomeAssistantError

            raise HomeAssistantError(
                translation_domain="inateck_wallbox",
                translation_key="control_invalid_limit",
            )
        await self.command("set_current", int(option.removesuffix(" A")))
