"""Mirror selected, validated upstream values without calculating power or energy."""

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WallboxConfigEntry
from .const import FIELDS
from .entity import WallboxEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WallboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        WallboxSensor(entry, field)
        for field in FIELDS
        if field.domain == "sensor" and field.key in entry.runtime_data.source.fields
    )


class WallboxSensor(WallboxEntity, SensorEntity):
    def __init__(self, entry, field):
        super().__init__(entry, field)
        self._attr_device_class = field.device_class
        self._attr_native_unit_of_measurement = field.unit
        if field.key == "energy_status":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if field.unit:
            self._attr_state_class = (
                SensorStateClass.TOTAL
                if field.device_class == "energy"
                else SensorStateClass.MEASUREMENT
            )

    @property
    def native_value(self):
        return self._source.value(self._field.key)
