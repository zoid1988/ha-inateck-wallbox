import json

import pytest
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.source import suggested_mapping


async def setup_entry(hass, source):
    device, mapping = source
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Synthetic Charger",
        unique_id="esphome_" + device.id,
        data={"backend": "esphome", "source_device_id": device.id, "entities": mapping},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def bridge_id(entity_registry, entry, key):
    field = "binary_sensor" if key == "connection" else "sensor"
    result = entity_registry.async_get_entity_id(
        field, DOMAIN, entry.entry_id + "_" + key
    )
    assert result is not None
    return result


async def test_ui_setup_with_suggested_sources(hass, source):
    device, mapping = source
    assert suggested_mapping(hass, device.id) == mapping
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": device.id, "name": "Synthetic Charger"}
    )
    assert result["step_id"] == "entities"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "backend": "esphome",
        "source_device_id": device.id,
        "entities": mapping,
    }
    await hass.async_block_till_done()


async def test_no_local_source_reports_alpha_requirement(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "no_sources"


async def test_non_esphome_device_is_not_accepted(hass, device_registry):
    other = MockConfigEntry(domain="mqtt")
    other.add_to_hass(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=other.entry_id,
        identifiers={("mqtt", "synthetic-unrelated-device")},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"source_device_id": device.id}
    )
    assert result["type"] is FlowResultType.FORM and result["errors"] == {
        "base": "invalid_source"
    }


async def test_duplicate_and_invalid_source(hass, source):
    device, _ = source
    await setup_entry(hass, source)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"source_device_id": device.id}
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "already_configured"
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"source_device_id": "missing"}
    )
    assert result["type"] is FlowResultType.FORM and result["errors"] == {
        "base": "invalid_source"
    }


async def test_wrong_device_or_duplicate_mapping_is_rejected(hass, source):
    device, mapping = source
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"source_device_id": device.id}
    )
    wrong = {**mapping, "power": mapping["status"]}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], wrong)
    assert result["errors"] == {"base": "invalid_entities"}


async def test_mirrored_values_units_and_state_updates(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    _, mapping = source
    expected = {
        "power": 1500,
        "current": 0,
        "current_limit": 13,
        "voltage": 394.7,
        "temperature": 23,
        "session_energy": 0.03,
        "total_energy": 1.234,
    }
    for key, value in expected.items():
        state = hass.states.get(bridge_id(entity_registry, entry, key))
        assert float(state.state) == pytest.approx(value)
    power = bridge_id(entity_registry, entry, "power")
    hass.states.async_set(mapping["power"], "2300", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert float(hass.states.get(power).state) == 2300
    hass.states.async_set(mapping["power"], "nan", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert hass.states.get(power).state == "unavailable"


async def test_connection_loss_marks_values_unavailable_without_zeroing(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    power = bridge_id(entity_registry, entry, "power")
    connection = bridge_id(entity_registry, entry, "connection")
    hass.states.async_set(mapping["connection"], "off")
    await hass.async_block_till_done()
    assert hass.states.get(connection).state == "off"
    assert hass.states.get(power).state == "unavailable"
    hass.states.async_set(mapping["connection"], "on")
    await hass.async_block_till_done()
    assert float(hass.states.get(power).state) == 1500
    hass.states.async_set(mapping["power"], "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(power).state == "unavailable"


async def test_diagnostics_omit_source_ids_names_and_measurements(hass, source):
    entry = await setup_entry(hass, source)
    device, mapping = source
    output = await async_get_config_entry_diagnostics(hass, entry)
    encoded = json.dumps(output)
    assert output["read_only"] and output["adapter"] == "esphome"
    assert output["available_fields"] == sorted(mapping)
    for private in [device.id, entry.entry_id, entry.title, *mapping.values()]:
        assert private not in encoded
    assert "1500" not in encoded and "394.7" not in encoded


async def test_unload_removes_entities_and_listeners(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    _, mapping = source
    power = bridge_id(entity_registry, entry, "power")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    restored = hass.states.get(power)
    assert restored.state == "unavailable" and restored.attributes["restored"]
    hass.states.async_set(mapping["power"], "2500", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert hass.states.get(power) is restored


async def test_reconfigure_preserves_identity_and_changes_mapping(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    device, mapping = source
    original_id = bridge_id(entity_registry, entry, "power")
    old_unique_id = entry.unique_id
    source_entry = hass.config_entries.async_get_entry(device.config_entry_id)
    alternative = entity_registry.async_get_or_create(
        "sensor",
        "esphome",
        "fixture_alternative_power",
        object_id_base="synthetic_alternative_power",
        device_id=device.id,
        config_entry=source_entry,
    )
    hass.states.async_set(alternative.entity_id, "2500", {"unit_of_measurement": "W"})
    updated = {**mapping, "power": alternative.entity_id}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["step_id"] == "entities"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], updated)
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "reconfigure_successful"
    )
    await hass.async_block_till_done()
    assert entry.unique_id == old_unique_id
    assert bridge_id(entity_registry, entry, "power") == original_id
    assert entry.data["entities"] == updated
    assert float(hass.states.get(original_id).state) == 2500


async def test_optional_fields_and_unsupported_units(hass, source, entity_registry):
    device, mapping = source
    minimal = {k: v for k, v in mapping.items() if k in ("status", "power")}
    entry = await setup_entry(hass, (device, minimal))
    assert (
        len(
            [
                e
                for e in entity_registry.entities.values()
                if e.config_entry_id == entry.entry_id
            ]
        )
        == 2
    )
    power = bridge_id(entity_registry, entry, "power")
    hass.states.async_set(mapping["power"], "42", {"unit_of_measurement": "V"})
    await hass.async_block_till_done()
    assert hass.states.get(power).state == "unavailable"


async def test_no_control_entities_or_services(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    entries = [
        e
        for e in entity_registry.entities.values()
        if e.config_entry_id == entry.entry_id
    ]
    assert {e.domain for e in entries} == {"sensor", "binary_sensor"}
    assert not hass.services.async_services().get(DOMAIN)


async def test_missing_source_fails_setup(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "backend": "esphome",
            "source_device_id": "missing",
            "entities": {
                "status": "sensor.missing_status",
                "power": "sensor.missing_power",
            },
        },
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_optional_mapping_can_be_removed_without_removing_sources(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    source_total = mapping["total_energy"]
    derived_total = bridge_id(entity_registry, entry, "total_energy")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    updated = {key: value for key, value in mapping.items() if key != "total_energy"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], updated)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert "total_energy" not in entry.data["entities"]
    assert entity_registry.async_get(derived_total) is None
    assert entity_registry.async_get(source_total) is not None
    assert hass.states.get(source_total).state == "1.234"
