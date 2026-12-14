"""Separate cloud diagnostics; local identities and accumulated energy stay intact."""

from homeassistant.helpers.entity import DeviceInfo, Entity, EntityCategory

from .const import DOMAIN, SourceField

CLOUD_FIELDS = (
    SourceField("status", "", ""),
    SourceField("power", "", "", unit="W", device_class="power"),
    SourceField("current", "", "", unit="A", device_class="current"),
    SourceField("current_limit", "", "", unit="A", device_class="current"),
    SourceField("voltage", "", "", unit="V", device_class="voltage"),
    SourceField("temperature", "", "", unit="°C", device_class="temperature"),
    SourceField("session_energy", "", "", unit="kWh", device_class="energy"),
    SourceField("transport_status", "", ""),
    SourceField("broker", "", "", domain="binary_sensor", device_class="connectivity"),
    SourceField("fresh", "", "", domain="binary_sensor"),
)


class CloudEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, field):
        self._source = entry.runtime_data.cloud
        self._field = field
        self._attr_unique_id = f"{entry.entry_id}_cloud_{field.key}"
        self._attr_translation_key = "cloud_" + field.key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Inateck",
            model="ESPHome observation adapter",
            via_device_id=entry.runtime_data.via_device_id,
        )

    @property
    def available(self):
        return self._source.available(self._field.key)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            self._source.async_subscribe(self._field.key, self.async_write_ha_state)
        )
