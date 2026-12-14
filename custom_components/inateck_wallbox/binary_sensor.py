"""Read-only indication of the existing source's BLE connection state."""

from homeassistant.components.binary_sensor import BinarySensorEntity

from .const import FIELDS_BY_KEY
from .entity import WallboxEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if "connection" in entry.runtime_data.source.fields:
        async_add_entities([WallboxConnection(entry, FIELDS_BY_KEY["connection"])])


class WallboxConnection(WallboxEntity, BinarySensorEntity):
    _attr_device_class = "connectivity"

    @property
    def is_on(self):
        return self._source.value("connection")
