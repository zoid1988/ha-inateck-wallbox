"""Prepared local control entities; unavailable while hardware release is locked."""

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo, Entity

from .const import DOMAIN
from .control import ControlError


class ControlEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_registry_enabled_default = False

    def __init__(self, entry, key):
        self._entry = entry
        self._control = entry.runtime_data.control
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Inateck",
            model="VCS-Z4-22S",
            via_device_id=entry.runtime_data.via_device_id,
        )

    @property
    def available(self):
        return self._control.available

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self._control.subscribe(self.async_write_ha_state))

    async def command(self, action, amps=0):
        try:
            await self._control.execute(action, amps)
        except ControlError as error:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="control_" + error.reason,
            ) from None


def register_when_supported(entry, async_add_entities, factory):
    added = False

    def update():
        nonlocal added
        if not added and entry.runtime_data.control.supported:
            added = True
            async_add_entities(factory())

    entry.async_on_unload(entry.runtime_data.control.subscribe(update))
    update()
