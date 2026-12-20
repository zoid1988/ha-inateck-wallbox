"""Local-only prepared start/stop actions, disabled and release locked."""

from homeassistant.components.button import ButtonEntity

from .control_entity import ControlEntity, register_when_supported


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.control is not None:
        register_when_supported(
            entry,
            async_add_entities,
            lambda: [ChargeButton(entry, "start"), ChargeButton(entry, "stop")],
        )


class ChargeButton(ControlEntity, ButtonEntity):
    def __init__(self, entry, action):
        super().__init__(entry, "control_" + action)
        self._action = action
        self._attr_icon = "mdi:play" if action == "start" else "mdi:stop"

    async def async_press(self):
        await self.command(self._action)
