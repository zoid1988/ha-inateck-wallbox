"""Complete passive local onboarding, from prerequisites through final save."""

import json
from pathlib import Path
from string import Formatter
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.entity_registry import RegistryEntryDisabler
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.source import LocalSource

from .test_local_setup_ux import suggestions
from .test_receiver_replacement import replacement, stage


async def choose(hass, result, step):
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def review(hass, source, mapping=None):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await choose(hass, result, "local")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"source_device_id": source[0].id, "name": "Review test wallbox"},
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], source[1] if mapping is None else mapping
    )


async def test_missing_receiver_guidance_rechecks_registry(hass, device_registry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await choose(hass, result, "local")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "local_waiting"
    assert result["description_placeholders"]["setup_url"] == (
        "https://github.com/zoid1988/ha-inateck-wallbox/blob/main/docs/local-setup.md"
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "local_waiting"
    parent = MockConfigEntry(domain="esphome")
    parent.add_to_hass(hass)
    device_registry.async_get_or_create(
        config_entry_id=parent.entry_id,
        identifiers={("esphome", "wizard-synthetic-node")},
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "local"
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    "problem,step", [("off", "local_review"), ("on", "local_review_energy_warning")]
)
async def test_normalized_preview_then_explicit_save(hass, source, problem, step):
    mapping = source[1]
    hass.states.async_set(mapping["energy_problem"], problem)
    hass.states.async_set(mapping["current"], "1000", {"unit_of_measurement": "mA"})
    hass.states.async_set(mapping["temperature"], "73.4", {"unit_of_measurement": "°F"})
    hass.states.async_set(mapping["status"], "SYNTHETIC-PRIVATE-[raw](invalid)")
    result = await review(hass, source)
    assert result["type"] is FlowResultType.MENU and result["step_id"] == step
    values = result["description_placeholders"]
    assert values["power"] == "1500 W"
    assert values["current"] == "1 A"
    assert values["temperature"] == "23 °C"
    assert values["total_energy"] == "1.234 kWh"
    assert values["reply_age"] == "—"
    assert values["mapped_count"] == values["available_count"] == str(len(mapping))
    assert "SYNTHETIC-PRIVATE" not in json.dumps(values)
    assert source[0].id not in json.dumps(values)
    assert not hass.config_entries.async_entries(DOMAIN)
    assert hass.states.get(mapping["power"]).state == "1.5"
    result = await choose(hass, result, "finish_local")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["entities"] == mapping
    entry = result["result"]
    assert entry.title == "Review test wallbox"
    assert entry.options["data_mode"] == "local_preferred"
    assert not entry.options.get("cloud_fallback", False)
    assert "origin" not in entry.data
    await hass.async_block_till_done()


async def test_preview_edit_refresh_and_cancel_are_passive(hass, source):
    mapping = {key: value for key, value in source[1].items() if key != "total_energy"}
    with patch.object(
        LocalSource, "async_subscribe", side_effect=AssertionError("preview subscribed")
    ):
        result = await review(hass, source, mapping)
        assert result["description_placeholders"]["total_energy"] == "—"
        result = await choose(hass, result, "entities")
        assert suggestions(result).get("total_energy") is None
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], mapping
        )
        hass.states.async_set(mapping["power"], "2.5", {"unit_of_measurement": "kW"})
        result = await choose(hass, result, "local_review")
        assert result["description_placeholders"]["power"] == "2500 W"
        hass.config_entries.flow.async_abort(result["flow_id"])
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_waiting_preview_does_not_turn_missing_values_into_zero(hass, source):
    mapping = source[1]
    hass.states.async_set(mapping["connection"], "off")
    result = await review(hass, source)
    assert result["step_id"] == "local_review_waiting"
    assert result["description_placeholders"]["power"] == "—"
    hass.states.async_set(mapping["connection"], "on")
    hass.states.async_set(mapping["power"], "0", {"unit_of_measurement": "W"})
    result = await choose(hass, result, "local_review")
    assert result["step_id"] == "local_review_energy_warning"
    assert result["description_placeholders"]["power"] == "0 W"


@pytest.mark.parametrize(
    "change,reason",
    [
        ("unit", "mapping_unit_power"),
        ("disabled", "mapping_disabled"),
        ("reused", "mapping_missing"),
    ],
)
async def test_save_revalidates_previewed_sources(
    hass, source, entity_registry, change, reason
):
    result = await review(hass, source)
    device, mapping = source
    if change == "unit":
        hass.states.async_set(mapping["power"], "12", {"unit_of_measurement": "V"})
    elif change == "disabled":
        entity_registry.async_update_entity(
            mapping["power"], disabled_by=RegistryEntryDisabler.USER
        )
    else:
        entity_registry.async_remove(mapping["power"])
        hass.states.async_remove(mapping["power"])
        replacement = entity_registry.async_get_or_create(
            "sensor",
            "esphome",
            "wizard-reused-power",
            object_id_base="wizard_reused",
            device_id=device.id,
            config_entry=hass.config_entries.async_get_entry(device.config_entry_id),
        )
        entity_registry.async_update_entity(
            replacement.entity_id, new_entity_id=mapping["power"]
        )
        hass.states.async_set(mapping["power"], "9000", {"unit_of_measurement": "W"})
    result = await choose(hass, result, "finish_local")
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "entities"
    assert result["errors"]["power"] == reason
    assert not hass.config_entries.async_entries(DOMAIN)
    assert suggestions(result)["power"] == mapping["power"]


@pytest.mark.parametrize(
    "change,reason", [("removed", "source_missing"), ("claimed", "already_configured")]
)
async def test_finish_rechecks_receiver_after_preview(
    hass, source, device_registry, change, reason
):
    result = await review(hass, source)
    if change == "removed":
        device_registry.async_remove_device(source[0].id)
    else:
        other = MockConfigEntry(
            domain=DOMAIN, data={"backend": "esphome", "source_device_id": source[0].id}
        )
        other.add_to_hass(hass)
    result = await choose(hass, result, "finish_local")
    assert result["type"] is FlowResultType.ABORT and result["reason"] == reason
    assert len(hass.config_entries.async_entries(DOMAIN)) == (change == "claimed")


def test_review_text_and_actions_are_complete_in_both_languages():
    root = (
        Path(__file__).resolve().parents[1]
        / "custom_components/inateck_wallbox/translations"
    )
    expected = {
        "power",
        "current",
        "current_limit",
        "voltage",
        "temperature",
        "session_energy",
        "total_energy",
        "reply_age",
        "mapped_count",
        "available_count",
    }
    for language in ("de", "en"):
        steps = json.loads((root / (language + ".json")).read_text())["config"]["step"]
        guidance = steps["local_waiting"]["description"]
        assert "https://" not in guidance
        assert {field for _, field, _, _ in Formatter().parse(guidance) if field} == {
            "setup_url"
        }
        for key in (
            "local_review",
            "local_review_waiting",
            "local_review_energy_warning",
            "confirm_source_replacement",
        ):
            placeholders = {
                field
                for _, field, _, _ in Formatter().parse(steps[key]["description"])
                if field
            }
            assert placeholders == expected
            if key != "confirm_source_replacement":
                assert set(steps[key]["menu_options"]) == {
                    "finish_local",
                    "entities",
                    "local",
                    "local_review",
                }


async def test_changing_receiver_discards_old_draft_but_keeps_name(
    hass, source, device_registry, entity_registry
):
    new, selected = replacement(hass, device_registry, entity_registry, source[1])
    result = await review(hass, source)
    result = await choose(hass, result, "local")
    assert suggestions(result)["source_device_id"] == source[0].id
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": new.id}
    )
    assert result["step_id"] == "entities"
    assert suggestions(result)["power"] == selected["power"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    result = await choose(hass, result, "finish_local")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["source_device_id"] == new.id
    assert result["data"]["entities"] == selected
    assert result["title"] == "Review test wallbox"
    await hass.async_block_till_done()


@pytest.mark.parametrize("removed", ["entity", "device"])
async def test_replacement_preview_handles_sources_disappearing_before_confirmation(
    hass, source, device_registry, entity_registry, removed
):
    entry, new, selected, result = await stage(
        hass, source, device_registry, entity_registry
    )
    before = dict(entry.data)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    assert result["description_placeholders"]["power"] == "1500 W"
    if removed == "entity":
        entity_registry.async_remove(selected["power"])
    else:
        device_registry.async_remove_device(new.id)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": False}
    )
    assert result["step_id"] == "confirm_source_replacement"
    assert result["description_placeholders"]["power"] == "—"
    assert dict(entry.data) == before
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["step_id"] == (
        "entities" if removed == "entity" else "replace_source"
    )
    assert result["errors"]
    assert dict(entry.data) == before
