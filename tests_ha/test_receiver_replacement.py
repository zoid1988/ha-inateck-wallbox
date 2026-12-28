"""Explicit replacement of a removed local source; no account or device I/O."""

import copy
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import DOMAIN

from .flow_helpers import edit_receiver
from .test_integration import bridge_id, setup_entry


def replacement(hass, device_registry, entity_registry, old_mapping):
    parent = MockConfigEntry(domain="esphome", title="Replacement receiver")
    parent.add_to_hass(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=parent.entry_id,
        identifiers={("esphome", "replacement-node")},
        name="Replacement receiver",
    )
    selected = {}
    for key, old in old_mapping.items():
        original = entity_registry.async_get(old)
        current = hass.states.get(old)
        entity = entity_registry.async_get_or_create(
            original.domain,
            "esphome",
            "replacement_" + key,
            object_id_base="replacement_" + key,
            device_id=device.id,
            config_entry=parent,
            original_name=original.original_name,
        )
        hass.states.async_set(entity.entity_id, current.state, dict(current.attributes))
        selected[key] = entity.entity_id
    return device, selected


async def start(hass, entry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    return await edit_receiver(hass, result)


async def stage(hass, source, device_registry, entity_registry):
    old, mapping = source
    entry = await setup_entry(hass, source)
    new, selected = replacement(hass, device_registry, entity_registry, mapping)
    device_registry.async_remove_device(old.id)
    await hass.async_block_till_done()
    result = await start(hass, entry)
    assert result["step_id"] == "replace_source"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": new.id}
    )
    assert result["step_id"] == "entities"
    return entry, new, selected, result


async def test_replacement_requires_confirmation_and_preserves_entry_and_entities(
    hass, source, device_registry, entity_registry
):
    entry, new, selected, result = await stage(
        hass, source, device_registry, entity_registry
    )
    before = copy.deepcopy(dict(entry.data))
    unique_id, title, options = entry.unique_id, entry.title, dict(entry.options)
    power = bridge_id(entity_registry, entry, "power")
    energy = bridge_id(entity_registry, entry, "total_energy")
    entity_registry.async_update_entity(power, name="Preserved custom name")
    hass.states.async_set(
        selected["total_energy"], "0.2", {"unit_of_measurement": "kWh"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    assert result["step_id"] == "confirm_source_replacement"
    assert entry.data == before
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": False}
    )
    assert result["errors"] == {"base": "replacement_confirmation_required"}
    assert entry.data == before
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["source_device_id"] == new.id
    assert entry.data["entities"] == selected
    assert (
        entry.unique_id == unique_id
        and entry.title == title
        and entry.options == options
    )
    assert bridge_id(entity_registry, entry, "power") == power
    assert bridge_id(entity_registry, entry, "total_energy") == energy
    assert entity_registry.async_get(power).name == "Preserved custom name"
    assert hass.states.get(energy).state == "0.2"  # No copied/added historical total.


async def test_cancel_before_confirmation_keeps_saved_configuration(
    hass, source, device_registry, entity_registry
):
    entry, _, selected, result = await stage(
        hass, source, device_registry, entity_registry
    )
    before = copy.deepcopy(dict(entry.data))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    hass.config_entries.flow.async_abort(result["flow_id"])
    assert entry.data == before


@pytest.mark.parametrize(
    "step",
    ["local", "entities", "replace_source", "replacement_entities", "confirmation"],
)
async def test_deleted_entry_ends_open_local_reconfiguration(
    hass, source, device_registry, entity_registry, step
):
    device, selected = source
    if step == "local":
        # A cloud entry can open local assignment without starting an account.
        entry = MockConfigEntry(domain=DOMAIN, data={"backend": "origin"})
        entry.add_to_hass(hass)
        result = await start(hass, entry)
        user_input = {"source_device_id": device.id}
    elif step == "entities":
        entry = await setup_entry(hass, source)
        result = await start(hass, entry)
        user_input = selected
    else:
        entry = await setup_entry(hass, source)
        new, selected = replacement(hass, device_registry, entity_registry, selected)
        device_registry.async_remove_device(device.id)
        await hass.async_block_till_done()
        result = await start(hass, entry)
        assert result["step_id"] == "replace_source"
        user_input = {"source_device_id": new.id}
        if step != "replace_source":
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], user_input
            )
            assert result["step_id"] == "entities"
            user_input = selected
        if step == "confirmation":
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], user_input
            )
            assert result["step_id"] == "confirm_source_replacement"
            user_input = {"confirm": True}
    saved_data = copy.deepcopy(dict(entry.data))
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_get_entry(entry.entry_id) is None
    bindings = {
        entity_id: entity_registry.async_get(entity_id).id
        for entity_id in selected.values()
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "entry_missing"
    await hass.async_block_till_done()
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert dict(entry.data) == saved_data
    assert all(
        entity_registry.async_get(entity_id).id == binding
        for entity_id, binding in bindings.items()
    )


async def test_pending_new_setup_cannot_claim_receiver_after_replacement(
    hass, source, device_registry, entity_registry
):
    entry, new, selected, replace_flow = await stage(
        hass, source, device_registry, entity_registry
    )
    new_flow = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={"source_device_id": new.id},
    )
    assert new_flow["step_id"] == "entities"
    replace_flow = await hass.config_entries.flow.async_configure(
        replace_flow["flow_id"], selected
    )
    replace_flow = await hass.config_entries.flow.async_configure(
        replace_flow["flow_id"], {"confirm": True}
    )
    assert replace_flow["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    before = copy.deepcopy(dict(entry.data))
    result = await hass.config_entries.flow.async_configure(
        new_flow["flow_id"], selected
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    await hass.async_block_till_done()
    assert entry.data == before
    assert hass.config_entries.async_entries(DOMAIN) == [entry]


@pytest.mark.parametrize("when", ["selection", "confirmation"])
async def test_receiver_already_claimed_by_another_entry_is_rejected(
    hass, source, device_registry, entity_registry, when
):
    entry, new, selected, result = await stage(
        hass, source, device_registry, entity_registry
    )
    before = copy.deepcopy(dict(entry.data))
    if when == "confirmation":
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], selected
        )
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Other wallbox",
        data={"backend": "esphome", "source_device_id": new.id},
    )
    other.add_to_hass(hass)
    if when == "selection":
        # Return to a fresh selection form after another entry claims the receiver.
        hass.config_entries.flow.async_abort(result["flow_id"])
        result = await start(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"confirm": True} if when == "confirmation" else {"source_device_id": new.id},
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "already_configured"
    )
    assert entry.data == before


@pytest.mark.parametrize("change", ["device", "mapping", "unit", "reused_name"])
async def test_changed_source_is_revalidated_at_confirmation(
    hass, source, device_registry, entity_registry, change
):
    entry, new, selected, result = await stage(
        hass, source, device_registry, entity_registry
    )
    before = copy.deepcopy(dict(entry.data))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    if change == "device":
        device_registry.async_remove_device(new.id)
    elif change == "mapping":
        entity_registry.async_remove(selected["power"])
    elif change == "reused_name":
        entity_registry.async_remove(selected["power"])
        hass.states.async_remove(selected["power"])
        substitute = entity_registry.async_get_or_create(
            "sensor",
            "esphome",
            "different_source_reusing_name",
            object_id_base="different_source",
            device_id=new.id,
            config_entry=hass.config_entries.async_get_entry(new.config_entry_id),
        )
        entity_registry.async_update_entity(
            substitute.entity_id, new_entity_id=selected["power"]
        )
        hass.states.async_set(selected["power"], "9000", {"unit_of_measurement": "W"})
    else:
        hass.states.async_set(selected["power"], "1", {"unit_of_measurement": "V"})
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == ("replace_source" if change == "device" else "entities")
    assert result["errors"]
    assert entry.data == before
    if change != "device":
        if change == "mapping":
            selected = {**selected, "power": selected["current"]}
            # A different measured quantity is not a valid correction either.
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], selected
            )
            assert result["step_id"] == "entities" and result["errors"]
        else:
            hass.states.async_set(selected["power"], "1", {"unit_of_measurement": "W"})
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], selected
            )
            assert result["step_id"] == "confirm_source_replacement"
        assert entry.data == before


async def test_offline_but_registered_receiver_keeps_normal_reconfigure(hass, source):
    entry = await setup_entry(hass, source)
    for entity in source[1].values():
        hass.states.async_set(entity, "unavailable")
    result = await start(hass, entry)
    assert result["step_id"] == "entities"


async def test_invalid_replacement_selection_has_no_saved_side_effects(
    hass, source, device_registry, entity_registry
):
    entry, _, _, result = await stage(hass, source, device_registry, entity_registry)
    before = copy.deepcopy(dict(entry.data))
    hass.config_entries.flow.async_abort(result["flow_id"])
    result = await start(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": "missing"}
    )
    assert result["errors"] == {"base": "invalid_source"}
    assert entry.data == before


async def test_account_data_and_options_are_preserved_without_account_request(
    hass, source, device_registry, entity_registry, monkeypatch
):
    entry, new, selected, result = await stage(
        hass, source, device_registry, entity_registry
    )
    # Keep this a storage/flow test: no source/account startup on reload.
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    link = {"synthetic_account_record": "PRIVATE-UNUSED"}
    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, "origin": link},
        options={"data_mode": "local_preferred", "cloud_fallback": False},
    )
    options = dict(entry.options)
    # Saved account/options changed after stage opened its dialog. Reopen using
    # the current revision; a stale dialog must no longer overwrite it.
    hass.config_entries.flow.async_abort(result["flow_id"])
    result = await start(hass, entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": new.id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["origin"] == link and entry.options == options
    reload.assert_awaited_once_with(entry.entry_id)


def test_replacement_forms_are_translated():
    for language in ("en", "de"):
        text = json.loads(
            (
                Path(__file__).resolve().parents[1]
                / "custom_components/inateck_wallbox/translations"
                / (language + ".json")
            ).read_text()
        )
        assert "source_device_id" in text["config"]["step"]["replace_source"]["data"]
        assert "confirm" in text["config"]["step"]["confirm_source_replacement"]["data"]
        assert text["config"]["error"]["replacement_confirmation_required"]
        assert text["config"]["abort"]["entry_missing"]
