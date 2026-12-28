"""Local-only setup explanations with synthetic registry/state fixtures."""

import json
from pathlib import Path

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.entity_registry import RegistryEntryDisabler

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.source import mapping_errors, valid_mapping

from .flow_helpers import edit_receiver
from .test_integration import bridge_id, setup_entry


async def start(hass, device):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"source_device_id": device.id}
    )


def suggestions(result):
    return {
        marker.schema: (marker.description or {}).get("suggested_value")
        for marker in result["data_schema"].schema
    }


async def save_review(hass, result):
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "finish_local"}
    )


@pytest.mark.parametrize(
    "field,unit,reason",
    [
        ("power", "°C", "mapping_unit_power"),
        ("current", "V", "mapping_unit_current"),
        ("voltage", "A", "mapping_unit_voltage"),
        ("temperature", "W", "mapping_unit_temperature"),
        ("session_energy", "W", "mapping_unit_energy"),
        ("total_energy", None, "mapping_unit_energy"),
    ],
)
async def test_units_explained_on_correct_field(hass, source, field, unit, reason):
    device, mapping = source
    hass.states.async_set(mapping[field], "12", {"unit_of_measurement": unit})
    result = await start(hass, device)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {field: reason}
    assert suggestions(result)[field] == mapping[field]
    # Runtime bindings stay structural: existing sources are not invalidated by
    # an intermittent unit fault during startup/reload.
    assert valid_mapping(hass, device.id, mapping)


async def test_duplicate_error_points_to_both_fields(hass, source):
    device, mapping = source
    result = await start(hass, device)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**mapping, "power": mapping["current"]}
    )
    assert result["errors"] == {
        "power": "mapping_duplicate",
        "current": "mapping_duplicate",
    }


async def test_cleared_optional_selection_does_not_return_after_error(hass, source):
    device, mapping = source
    submitted = {k: v for k, v in mapping.items() if k != "total_energy"}
    submitted["power"] = mapping["current"]
    result = await start(hass, device)
    assert suggestions(result)["total_energy"] == mapping["total_energy"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], submitted
    )
    assert suggestions(result)["total_energy"] is None
    assert suggestions(result)["power"] == mapping["current"]
    submitted["power"] = mapping["power"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], submitted
    )
    result = await save_review(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "total_energy" not in result["data"]["entities"]
    await hass.async_block_till_done()


@pytest.mark.parametrize("state", ["unknown", "unavailable", None])
async def test_offline_sources_do_not_block_setup(hass, source, state):
    device, mapping = source
    for entity_id in mapping.values():
        if state is None:
            hass.states.async_remove(entity_id)
        else:
            hass.states.async_set(entity_id, state)
    result = await start(hass, device)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["step_id"] == "local_review_waiting"
    result = await save_review(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_compatible_units_are_not_forced_to_canonical_values(hass, source):
    device, mapping = source
    for field, unit, value in [
        ("power", "kW", "1.5"),
        ("current", "mA", "1000"),
        ("voltage", "mV", "230000"),
        ("temperature", "°F", "73.4"),
        ("total_energy", "Wh", "1234"),
    ]:
        hass.states.async_set(mapping[field], value, {"unit_of_measurement": unit})
    result = await start(hass, device)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    result = await save_review(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_registry_failures_have_specific_reasons(hass, source, entity_registry):
    device, mapping = source
    minimal = {"status": mapping["status"], "power": mapping["power"]}
    assert mapping_errors(hass, device.id, {}) == {
        "status": "mapping_required",
        "power": "mapping_required",
    }
    assert mapping_errors(hass, device.id, {**minimal, "power": "sensor.removed"}) == {
        "power": "mapping_missing"
    }
    assert mapping_errors(hass, "other-device", minimal) == {
        "status": "mapping_device",
        "power": "mapping_device",
    }
    assert mapping_errors(
        hass, device.id, {**minimal, "connection": mapping["current"]}
    ) == {"connection": "mapping_domain"}
    assert mapping_errors(hass, device.id, {**minimal, "power": []}) == {
        "power": "mapping_selection"
    }
    entity_registry.async_update_entity(
        mapping["power"], disabled_by=RegistryEntryDisabler.USER
    )
    assert mapping_errors(hass, device.id, minimal) == {"power": "mapping_disabled"}
    assert not valid_mapping(hass, device.id, minimal)


async def test_invalid_reconfigure_preserves_identity_and_existing_configuration(
    hass, source, entity_registry
):
    _, mapping = source
    entry = await setup_entry(hass, source)
    total = bridge_id(entity_registry, entry, "total_energy")
    before = dict(entry.data)
    hass.states.async_set(mapping["power"], "22", {"unit_of_measurement": "V"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await edit_receiver(hass, result)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["errors"] == {"power": "mapping_unit_power"}
    assert entry.data == before
    assert bridge_id(entity_registry, entry, "total_energy") == total
    hass.states.async_set(mapping["power"], "1500", {"unit_of_measurement": "W"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert bridge_id(entity_registry, entry, "total_energy") == total
    assert hass.states.get(total).state == "1.234"


async def test_duration_unit_check_uses_duration_not_power(
    hass, source, entity_registry
):
    device, mapping = source
    parent = hass.config_entries.async_get_entry(device.config_entry_id)
    age = entity_registry.async_get_or_create(
        "sensor",
        "esphome",
        "local-ux-reply-age",
        device_id=device.id,
        config_entry=parent,
    )
    selected = {**mapping, "reply_age": age.entity_id}
    hass.states.async_set(age.entity_id, "1", {"unit_of_measurement": "W"})
    assert mapping_errors(hass, device.id, selected, check_units=True) == {
        "reply_age": "mapping_unit_duration"
    }
    hass.states.async_set(age.entity_id, "1", {"unit_of_measurement": "min"})
    assert mapping_errors(hass, device.id, selected, check_units=True) == {}


def test_local_setup_text_is_complete_in_both_languages():
    root = Path(__file__).resolve().parents[1]
    reasons = {
        "mapping_" + r
        for r in [
            "required",
            "selection",
            "missing",
            "device",
            "domain",
            "disabled",
            "duplicate",
            "unit_power",
            "unit_current",
            "unit_voltage",
            "unit_temperature",
            "unit_energy",
            "unit_duration",
        ]
    }
    for language in ["de", "en"]:
        text = json.loads(
            (
                root / f"custom_components/inateck_wallbox/translations/{language}.json"
            ).read_text()
        )
        assert reasons <= text["config"]["error"].keys()
        assert {"power", "connection", "reply_age", "total_energy"} <= text["config"][
            "step"
        ]["entities"]["data_description"].keys()


@pytest.mark.parametrize(
    "change,reason", [("remove", "mapping_missing"), ("disable", "mapping_disabled")]
)
async def test_source_disappearing_while_form_open_is_explained(
    hass, source, entity_registry, change, reason
):
    device, mapping = source
    result = await start(hass, device)
    if change == "remove":
        entity_registry.async_remove(mapping["power"])
    else:
        entity_registry.async_update_entity(
            mapping["power"], disabled_by=RegistryEntryDisabler.USER
        )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"power": reason}


async def test_bad_unit_metadata_has_a_fixed_error_without_echoing_values(hass, source):
    device, mapping = source
    hass.states.async_set(
        mapping["power"], "12", {"unit_of_measurement": ["private-shaped-marker"]}
    )
    result = await start(hass, device)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["errors"] == {"power": "mapping_unit_power"}
    assert "private-shaped-marker" not in str(result)
