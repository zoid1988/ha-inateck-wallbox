import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import FIELDS


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture
def source(hass, device_registry, entity_registry):
    entry = MockConfigEntry(domain="esphome", title="Synthetic ESP")
    entry.add_to_hass(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("esphome", "synthetic-node")},
        name="Synthetic ESP",
    )
    values = {
        "status": ("Ladestecker nicht eingesteckt", None),
        "power": ("1.5", "kW"),
        "current": ("0", "A"),
        "current_limit": ("13", "A"),
        "voltage": ("394.7", "V"),
        "temperature": ("23", "°C"),
        "session_energy": ("30", "Wh"),
        "total_energy": ("1.234", "kWh"),
        "connection": ("on", None),
        "energy_status": ("Synthetic recorded energy warning", None),
        "energy_problem": ("on", None),
    }
    mapping = {}
    for field in FIELDS:
        if field.key not in values:
            continue
        entity = entity_registry.async_get_or_create(
            field.domain,
            "esphome",
            "fixture_" + field.key,
            object_id_base="synthetic_" + field.key,
            device_id=device.id,
            config_entry=entry,
            original_name=field.original_name,
        )
        value, unit = values[field.key]
        hass.states.async_set(
            entity.entity_id, value, {"unit_of_measurement": unit} if unit else {}
        )
        mapping[field.key] = entity.entity_id
    return device, mapping
