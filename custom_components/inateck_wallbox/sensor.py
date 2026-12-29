"""Mirror selected, validated upstream values without calculating power or energy."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WallboxConfigEntry
from ._protocol.diagnostics import WORK_STATES
from .cloud import CLOUD_STATUSES
from .cloud_entity import CLOUD_FIELDS, CloudEntity
from .const import (
    ACTIVE_SOURCE_FIELD,
    BACKEND_ORIGIN,
    CONF_BACKEND,
    FIELDS,
    LOCAL_STATUS_FIELD,
    LOCAL_STATUSES,
)
from .control import PHASES
from .control_entity import ControlEntity, register_when_supported
from .entity import WallboxEntity
from .journal_sensor import register_journal_sensors


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WallboxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    register_journal_sensors(entry, async_add_entities)
    async_add_entities(
        WallboxSensor(entry, field)
        for field in (*FIELDS, ACTIVE_SOURCE_FIELD, LOCAL_STATUS_FIELD)
        if field.domain == "sensor" and field.key in entry.runtime_data.source.fields
    )
    async_add_entities(
        CloudSensor(entry, field) for field in CLOUD_FIELDS if field.domain == "sensor"
    )
    if entry.runtime_data.control is not None:
        register_when_supported(
            entry, async_add_entities, lambda: [ControlStatus(entry)]
        )


class CloudSensor(CloudEntity, SensorEntity):
    def __init__(self, entry, field):
        super().__init__(entry, field)
        self._attr_device_class = field.device_class
        self._attr_native_unit_of_measurement = field.unit
        if field.key in ("status", "transport_status"):
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(
                WORK_STATES if field.key == "status" else CLOUD_STATUSES
            )
        if field.unit and field.device_class != "energy":
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        return self._source.value(self._field.key)


class WallboxSensor(WallboxEntity, SensorEntity):
    def __init__(self, entry, field):
        super().__init__(entry, field)
        self._attr_device_class = field.device_class
        self._attr_native_unit_of_measurement = field.unit
        if field.key == "active_source":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ["local", "cloud", "none"]
        elif field.key == "local_status":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(LOCAL_STATUSES)
        elif field.key == "status" and entry.data.get(CONF_BACKEND) == BACKEND_ORIGIN:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(WORK_STATES)
        if field.key in ("energy_status", "active_source", "local_status", "reply_age"):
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


class ControlStatus(ControlEntity, SensorEntity):
    _attr_entity_registry_enabled_default = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = sorted(
        PHASES
        | {
            "offline",
            "unsupported",
            "pending",
            "invalid_reply",
            "invalid_limit",
            "installation_limit",
            "busy",
        }
    )

    def __init__(self, entry):
        super().__init__(entry, "control_status")

    @property
    def available(self):
        return not self._control.stopped

    @property
    def native_value(self):
        return self._control.status
