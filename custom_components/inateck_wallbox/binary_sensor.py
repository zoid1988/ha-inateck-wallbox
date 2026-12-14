"""Read-only upstream connection and energy-quality indications."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory

from .const import FIELDS
from .entity import WallboxEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        WallboxBinarySensor(entry, field)
        for field in FIELDS
        if field.domain == "binary_sensor"
        and field.key in entry.runtime_data.source.fields
    )


class WallboxBinarySensor(WallboxEntity, BinarySensorEntity):
    def __init__(self, entry, field):
        super().__init__(entry, field)
        self._attr_device_class = field.device_class
        if field.key == "energy_problem":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self):
        return self._source.value(self._field.key)
