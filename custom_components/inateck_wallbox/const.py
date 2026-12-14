"""Read-only ESPHome adapter fields; no charger addresses or credentials."""

from dataclasses import dataclass

DOMAIN = "inateck_wallbox"
CONF_SOURCE_DEVICE = "source_device_id"
CONF_ENTITIES = "entities"
CONF_BACKEND = "backend"
BACKEND_ESPHOME = "esphome"


@dataclass(frozen=True)
class SourceField:
    key: str
    original_name: str
    suffix: str
    domain: str = "sensor"
    required: bool = False
    unit: str | None = None
    device_class: str | None = None


FIELDS = (
    SourceField(
        "status", "Inateck Wallbox Betriebsstatus", "betriebsstatus", required=True
    ),
    SourceField(
        "power",
        "Inateck Wallbox Ladeleistung",
        "ladeleistung",
        required=True,
        unit="W",
        device_class="power",
    ),
    SourceField(
        "current", "Inateck Wallbox Strom", "strom", unit="A", device_class="current"
    ),
    SourceField(
        "current_limit",
        "Inateck Wallbox Ladestromvorgabe",
        "ladestromvorgabe",
        unit="A",
        device_class="current",
    ),
    SourceField(
        "voltage",
        "Inateck Wallbox Spannung",
        "spannung",
        unit="V",
        device_class="voltage",
    ),
    SourceField(
        "temperature",
        "Inateck Wallbox Temperatur",
        "temperatur",
        unit="°C",
        device_class="temperature",
    ),
    SourceField(
        "session_energy",
        "Inateck Wallbox Ladeenergie Sitzung",
        "ladeenergie_sitzung",
        unit="kWh",
        device_class="energy",
    ),
    SourceField(
        "total_energy",
        "Inateck Wallbox Energie Zaehler",
        "energie_zaehler",
        unit="kWh",
        device_class="energy",
    ),
    SourceField(
        "connection",
        "Inateck Wallbox BLE Verbindung",
        "ble_verbindung",
        domain="binary_sensor",
        device_class="connectivity",
    ),
)
FIELDS_BY_KEY = {field.key: field for field in FIELDS}
