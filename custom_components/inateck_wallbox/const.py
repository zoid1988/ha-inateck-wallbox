"""Read-only ESPHome adapter fields; no charger addresses or credentials."""

from dataclasses import dataclass

DOMAIN = "inateck_wallbox"
CONF_SOURCE_DEVICE = "source_device_id"
CONF_ENTITIES = "entities"
CONF_ENTITY_BINDINGS = "entity_registry_ids"
CONF_BACKEND = "backend"
BACKEND_ESPHOME = "esphome"
BACKEND_ORIGIN = "origin"
CONF_IDENTITY = "wallbox_identity"
CONF_MODE = "data_mode"
CONF_FALLBACK = "cloud_fallback"
CONF_RETAINED_FIELDS = "retained_local_fields"
MODE_LOCAL = "local"
MODE_LOCAL_PREFERRED = "local_preferred"
MODE_CLOUD = "cloud"


@dataclass(frozen=True)
class SourceField:
    key: str
    original_name: str
    suffix: str
    domain: str = "sensor"
    required: bool = False
    unit: str | None = None
    device_class: str | None = None
    requires_connection: bool = True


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
        "energy_status",
        "Inateck Wallbox Energie Erfassung",
        "energie_erfassung",
        requires_connection=False,
    ),
    SourceField(
        "energy_problem",
        "Inateck Wallbox Energie Datenqualitaet",
        "energie_datenqualitaet",
        domain="binary_sensor",
        device_class="problem",
        requires_connection=False,
    ),
    SourceField(
        "connection",
        "Inateck Wallbox BLE Verbindung",
        "ble_verbindung",
        domain="binary_sensor",
        device_class="connectivity",
        requires_connection=False,
    ),
    SourceField(
        "receiver_connection",
        "ESP HA Datenverbindung",
        "esp_ha_datenverbindung",
        domain="binary_sensor",
        device_class="connectivity",
        requires_connection=False,
    ),
    SourceField(
        "receiver_confirmed",
        "ESP HA Lebenszeichen bestätigt",
        "esp_ha_lebenszeichen_bestaetigt",
        domain="binary_sensor",
        device_class="connectivity",
        requires_connection=False,
    ),
    SourceField(
        "reply_age",
        "Inateck Wallbox Letzte gültige Antwort Alter",
        "letzte_gueltige_antwort_alter",
        unit="s",
        device_class="duration",
        requires_connection=False,
    ),
)
FIELDS_BY_KEY = {field.key: field for field in FIELDS}

ACTIVE_SOURCE_FIELD = SourceField("active_source", "", "")
LOCAL_STATUS_FIELD = SourceField("local_status", "", "")
LOCAL_MAX_REPLY_AGE_SECONDS = 60
LOCAL_STATUSES = (
    "receiver_unavailable",
    "receiver_unconfirmed",
    "connection_unknown",
    "wallbox_disconnected",
    "freshness_unknown",
    "stale",
    "waiting_for_data",
    "source_unavailable",
    "freshness_unmonitored",
    "receiving",
)
