"""Journal entities: no energy integration, backfilling or accumulating statistics."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.util import dt as dt_util

from .const import DOMAIN

JOURNAL_FIELDS = {
    "journal": (None, None),
    "journal_last_energy": ("kWh", SensorDeviceClass.ENERGY),
    "journal_last_cost": (None, SensorDeviceClass.MONETARY),
    "journal_last_duration": ("s", SensorDeviceClass.DURATION),
    "journal_today_energy": ("kWh", SensorDeviceClass.ENERGY),
    "journal_today_cost": (None, SensorDeviceClass.MONETARY),
    "journal_month_energy": ("kWh", SensorDeviceClass.ENERGY),
    "journal_month_cost": (None, SensorDeviceClass.MONETARY),
}


def register_journal_sensors(entry, async_add_entities):
    journal = entry.runtime_data.journal
    added = False

    def add():
        nonlocal added
        if not added and journal.visible:
            added = True
            async_add_entities(JournalSensor(entry, key) for key in JOURNAL_FIELDS)

    entry.async_on_unload(journal.subscribe(add))
    add()


class JournalSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry, key):
        self.journal = entry.runtime_data.journal
        self.key = key
        self._attr_unique_id = entry.entry_id + "_" + key
        self._attr_translation_key = key
        unit, device_class = JOURNAL_FIELDS[key]
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = (
            self.journal.book.settings["currency"]
            if device_class == SensorDeviceClass.MONETARY
            else unit
        )
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        if key == "journal":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = [
                "disabled",
                "waiting",
                "idle",
                "recording",
                "paused",
                "storage_error",
            ]

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.journal.subscribe(self.async_write_ha_state))

    @property
    def available(self):
        return not self.journal.closed and (
            self.key == "journal" or not self.journal.invalid_storage
        )

    @property
    def native_unit_of_measurement(self):
        unit, device_class = JOURNAL_FIELDS[self.key]
        return (
            self.journal.book.settings["currency"]
            if device_class == SensorDeviceClass.MONETARY
            else unit
        )

    @property
    def native_value(self):
        if self.key == "journal":
            return self.journal.status
        book = self.journal.book
        if self.key.startswith("journal_last_"):
            row = book.public_row(book.records[-1]) if book.records else None
            field = self.key.removeprefix("journal_last_")
            return (
                row.get(
                    {
                        "energy": "energy_kwh",
                        "cost": "cost",
                        "duration": "duration_seconds",
                    }[field]
                )
                if row
                else None
            )
        period = book.summary(
            dt_util.utcnow(), month=self.key.startswith("journal_month_")
        )
        return period["cost" if self.key.endswith("_cost") else "energy_kwh"]

    @property
    def extra_state_attributes(self):
        book = self.journal.book
        if self.key == "journal":
            return {
                "currency": book.settings["currency"],
                "timezone": book.settings["timezone"],
                "records_retained": len(book.records),
                "retention_records": 500,
                "recent_sessions": book.rows(10),
                "today": book.summary(dt_util.utcnow()),
                "month": book.summary(dt_util.utcnow(), month=True),
            }
        return None
