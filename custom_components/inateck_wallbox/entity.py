"""Common read-only entity behavior and state subscriptions."""

from homeassistant.helpers.entity import DeviceInfo, Entity

from . import WallboxConfigEntry
from .const import DOMAIN, SourceField


class WallboxEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: WallboxConfigEntry, field: SourceField):
        self._source = entry.runtime_data.source
        self._field = field
        self._attr_unique_id = f"{entry.entry_id}_{field.key}"
        self._attr_translation_key = field.key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Inateck",
            model="ESPHome observation adapter",
            via_device_id=entry.runtime_data.via_device_id,
        )

    @property
    def available(self) -> bool:
        return self._source.available(self._field.key)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self._source.async_subscribe(self._field.key, self.async_write_ha_state)
        )
