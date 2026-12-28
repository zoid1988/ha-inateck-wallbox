"""Structural source repairs use HA reconfiguration; no device/account calls."""

import copy
from unittest.mock import AsyncMock

import pytest
from homeassistant.components.repairs import FlowType, repairs_flow_manager
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_registry import RegistryEntryDisabler
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.source_issue import (
    async_update_source_issue,
    source_issue_id,
)

from .test_integration import bridge_id, setup_entry
from .test_receiver_replacement import replacement


def issue(hass, entry):
    return ir.async_get(hass).async_get_issue(DOMAIN, source_issue_id(entry.entry_id))


async def repair(hass, entry):
    assert await async_setup_component(hass, "repairs", {})
    return await repairs_flow_manager(hass).async_init(
        DOMAIN, context={"issue_id": source_issue_id(entry.entry_id)}
    )


async def missing_entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Synthetic missing receiver",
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
    return entry


async def test_missing_source_has_entry_bound_repair_and_no_saved_side_effect(hass):
    entry = await missing_entry(hass)
    before = copy.deepcopy(dict(entry.data))
    problem = issue(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert problem.is_fixable
    assert problem.config_entry_id == entry.entry_id
    assert problem.data == {"entry_id": entry.entry_id}
    result = await repair(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert dict(entry.data) == before
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert issue(hass, entry) is not None


async def test_explicit_repair_confirmation_hands_off_without_clearing_issue(hass):
    entry = await missing_entry(hass)
    result = await repair(hass, entry)
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure"
    flow_type, flow_id = result["next_flow"]
    assert flow_type is FlowType.CONFIG_FLOW
    flow = hass.config_entries.flow.async_get(flow_id)
    assert flow["context"]["source"] == SOURCE_RECONFIGURE
    assert flow["context"]["entry_id"] == entry.entry_id
    assert flow["step_id"] == "replace_source"
    assert issue(hass, entry) is not None
    hass.config_entries.flow.async_abort(flow_id)
    assert issue(hass, entry) is not None


async def test_repair_reuses_existing_reconfiguration(hass):
    entry = await missing_entry(hass)
    existing = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await repair(hass, entry)
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    assert result["next_flow"] == (FlowType.CONFIG_FLOW, existing["flow_id"])
    assert len(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == 1
    assert issue(hass, entry) is not None


@pytest.mark.parametrize("key", ["status", "power", "total_energy"])
async def test_removed_assignment_raises_repair_while_loaded(
    hass, source, entity_registry, key
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    assert issue(hass, entry) is None
    entity_registry.async_remove(mapping[key])
    hass.states.async_remove(mapping[key])
    await hass.async_block_till_done()
    assert issue(hass, entry) is not None
    assert (
        hass.states.get(bridge_id(entity_registry, entry, key)).state == "unavailable"
    )
    if key != "power":
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "power")).state
            == "1500.0"
        )


async def test_disabled_source_and_reenabled_source_update_issue(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    entity_registry.async_update_entity(
        mapping["power"], disabled_by=RegistryEntryDisabler.USER
    )
    await hass.async_block_till_done()
    assert issue(hass, entry) is not None
    entity_registry.async_update_entity(mapping["power"], disabled_by=None)
    await hass.async_block_till_done()
    assert issue(hass, entry) is None


async def test_device_removal_raises_issue_while_loaded(hass, source, device_registry):
    entry = await setup_entry(hass, source)
    device, _ = source
    device_registry.async_remove_device(device.id)
    await hass.async_block_till_done()
    assert issue(hass, entry) is not None


async def test_recovery_while_repair_is_open_needs_no_reconfiguration(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    before = copy.deepcopy(dict(entry.data))
    entity_registry.async_update_entity(
        mapping["power"], disabled_by=RegistryEntryDisabler.USER
    )
    await hass.async_block_till_done()
    result = await repair(hass, entry)
    entity_registry.async_update_entity(mapping["power"], disabled_by=None)
    await hass.async_block_till_done()
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert issue(hass, entry) is None
    assert dict(entry.data) == before
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


@pytest.mark.parametrize("recovery", ["before_open", "while_open"])
async def test_repair_restarts_failed_setup_after_sources_recover(
    hass, source, entity_registry, recovery
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    power = bridge_id(entity_registry, entry, "power")
    energy = bridge_id(entity_registry, entry, "total_energy")
    entity_registry.async_update_entity(power, name="Preserved repair-test power")
    power_binding = entity_registry.async_get(power).id
    energy_binding = entity_registry.async_get(energy).id
    saved_data = copy.deepcopy(dict(entry.data))
    saved_identity = (entry.unique_id, entry.title, dict(entry.options))
    assert await hass.config_entries.async_unload(entry.entry_id)
    entity_registry.async_update_entity(
        mapping["power"], disabled_by=RegistryEntryDisabler.USER
    )
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert issue(hass, entry) is not None
    if recovery == "before_open":
        entity_registry.async_update_entity(mapping["power"], disabled_by=None)
        await hass.async_block_till_done()
    result = await repair(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"
    if recovery == "while_open":
        entity_registry.async_update_entity(mapping["power"], disabled_by=None)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert dict(entry.data) == saved_data
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure"
    flow_type, flow_id = result["next_flow"]
    assert flow_type is FlowType.CONFIG_FLOW
    assert hass.config_entries.flow.async_get(flow_id)["step_id"] == "entities"
    result = await hass.config_entries.flow.async_configure(flow_id, mapping)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert issue(hass, entry) is None
    assert dict(entry.data) == saved_data
    assert (entry.unique_id, entry.title, dict(entry.options)) == saved_identity
    assert bridge_id(entity_registry, entry, "power") == power
    assert bridge_id(entity_registry, entry, "total_energy") == energy
    assert entity_registry.async_get(power).id == power_binding
    assert entity_registry.async_get(energy).id == energy_binding
    assert entity_registry.async_get(power).name == "Preserved repair-test power"
    assert float(hass.states.get(power).state) == 1500
    assert float(hass.states.get(energy).state) == pytest.approx(1.234)
    hass.states.async_set(mapping["power"], "2.5", {"unit_of_measurement": "kW"})
    await hass.async_block_till_done()
    assert float(hass.states.get(power).state) == 2500
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


@pytest.mark.parametrize("finish", ["cancel", "confirm"])
async def test_failed_setup_repair_can_replace_removed_receiver(
    hass, source, device_registry, entity_registry, finish
):
    old, mapping = source
    entry = await setup_entry(hass, source)
    power = bridge_id(entity_registry, entry, "power")
    energy = bridge_id(entity_registry, entry, "total_energy")
    entity_registry.async_update_entity(power, name="Preserved replacement-test power")
    power_binding = entity_registry.async_get(power).id
    energy_binding = entity_registry.async_get(energy).id
    wallbox_device = entity_registry.async_get(power).device_id
    new, selected = replacement(hass, device_registry, entity_registry, mapping)
    hass.states.async_set(
        selected["total_energy"], "0.2", {"unit_of_measurement": "kWh"}
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred", "cloud_fallback": False}
    )
    device_registry.async_remove_device(old.id)
    await hass.async_block_till_done()
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert issue(hass, entry) is not None
    saved_data = copy.deepcopy(dict(entry.data))
    saved_identity = (entry.unique_id, entry.title, dict(entry.options))
    result = await repair(hass, entry)
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    flow_type, flow_id = result["next_flow"]
    assert flow_type is FlowType.CONFIG_FLOW
    assert hass.config_entries.flow.async_get(flow_id)["step_id"] == "replace_source"
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"source_device_id": new.id}
    )
    assert result["step_id"] == "entities"
    result = await hass.config_entries.flow.async_configure(flow_id, selected)
    assert result["step_id"] == "confirm_source_replacement"
    assert dict(entry.data) == saved_data
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert issue(hass, entry) is not None
    if finish == "cancel":
        hass.config_entries.flow.async_abort(flow_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.SETUP_ERROR
        assert dict(entry.data) == saved_data
        assert issue(hass, entry) is not None
    else:
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"confirm": True}
        )
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert issue(hass, entry) is None
        assert entry.data["source_device_id"] == new.id
        assert entry.data["entities"] == selected
        assert entity_registry.async_get(power).device_id == wallbox_device
        assert device_registry.async_get(wallbox_device).via_device_id == new.id
        assert float(hass.states.get(power).state) == 1500
        # A new receiver's counter is shown directly, without copying the old total.
        assert float(hass.states.get(energy).state) == pytest.approx(0.2)
        hass.states.async_set(selected["power"], "2.5", {"unit_of_measurement": "kW"})
        await hass.async_block_till_done()
        assert float(hass.states.get(power).state) == 2500
    assert (entry.unique_id, entry.title, dict(entry.options)) == saved_identity
    assert bridge_id(entity_registry, entry, "power") == power
    assert bridge_id(entity_registry, entry, "total_energy") == energy
    assert entity_registry.async_get(power).id == power_binding
    assert entity_registry.async_get(energy).id == energy_binding
    assert entity_registry.async_get(power).name == "Preserved replacement-test power"
    assert all(entity_registry.async_get(entity_id) for entity_id in selected.values())
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_offline_states_and_unit_errors_do_not_create_structural_repairs(
    hass, source
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    for entity_id in mapping.values():
        hass.states.async_set(entity_id, "unavailable")
    await hass.async_block_till_done()
    assert not async_update_source_issue(hass, entry)
    assert issue(hass, entry) is None
    hass.states.async_set(mapping["power"], "7", {"unit_of_measurement": "V"})
    await hass.async_block_till_done()
    assert issue(hass, entry) is None


async def test_renaming_bound_source_does_not_create_issue(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    entity_registry.async_update_entity(
        mapping["power"], new_entity_id="sensor.synthetic_renamed_power"
    )
    await hass.async_block_till_done()
    assert issue(hass, entry) is None
    assert entry.data["entities"]["power"] == "sensor.synthetic_renamed_power"


async def test_reused_name_does_not_clear_issue(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    device, mapping = source
    entity_registry.async_remove(mapping["power"])
    hass.states.async_remove(mapping["power"])
    replacement = entity_registry.async_get_or_create(
        "sensor",
        "esphome",
        "different_identity",
        object_id_base="synthetic_other",
        device_id=device.id,
        config_entry=hass.config_entries.async_get_entry(device.config_entry_id),
    )
    entity_registry.async_update_entity(
        replacement.entity_id, new_entity_id=mapping["power"]
    )
    await hass.async_block_till_done()
    assert issue(hass, entry) is not None


async def test_explicit_optional_removal_clears_issue_and_preserves_entry(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    unique_id = entry.unique_id
    entity_registry.async_remove(mapping["total_energy"])
    await hass.async_block_till_done()
    assert issue(hass, entry) is not None
    result = await repair(hass, entry)
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    flow_id = result["next_flow"][1]
    result = await hass.config_entries.flow.async_configure(
        flow_id, {k: v for k, v in mapping.items() if k != "total_energy"}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert issue(hass, entry) is None
    assert entry.unique_id == unique_id
    assert entry.state is ConfigEntryState.LOADED


async def test_ignored_problem_stays_ignored_across_checks_and_unload(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    entity_registry.async_remove(mapping["power"])
    await hass.async_block_till_done()
    ir.async_ignore_issue(hass, DOMAIN, source_issue_id(entry.entry_id), True)
    ignored = issue(hass, entry).dismissed_version
    assert ignored is not None
    async_update_source_issue(hass, entry)
    assert issue(hass, entry).dismissed_version == ignored
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert issue(hass, entry).dismissed_version == ignored
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert issue(hass, entry).dismissed_version == ignored


async def test_cloud_only_mode_clears_local_repair_without_rebinding(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    entity_registry.async_remove(mapping["power"])
    await hass.async_block_till_done()
    assert issue(hass, entry) is not None
    before = copy.deepcopy(dict(entry.data))
    # Test the structural policy helper; do not start an account/cloud transport.
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(entry, options={"data_mode": "cloud"})
    assert not async_update_source_issue(hass, entry)
    assert issue(hass, entry) is None
    assert dict(entry.data) == before


async def test_failed_setup_repair_respects_switch_to_cloud_mode(hass, monkeypatch):
    entry = await missing_entry(hass)
    result = await repair(hass, entry)
    before = copy.deepcopy(dict(entry.data))
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    # Mode policy only: do not start an account or cloud transport.
    hass.config_entries.async_update_entry(entry, options={"data_mode": "cloud"})
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert issue(hass, entry) is None
    assert dict(entry.data) == before
    assert entry.options["data_mode"] == "cloud"
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    reload.assert_not_awaited()


async def test_entry_removal_removes_bound_issue(hass):
    entry = await missing_entry(hass)
    assert issue(hass, entry) is not None
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert issue(hass, entry) is None


async def test_deleted_entry_while_repair_open_does_not_start_new_flow(hass):
    entry = await missing_entry(hass)
    result = await repair(hass, entry)
    assert await hass.config_entries.async_remove(entry.entry_id)
    result = await repairs_flow_manager(hass).async_configure(result["flow_id"], {})
    assert result["reason"] == "entry_missing"
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_repairs_are_independent_for_multiple_entries(hass):
    first = await missing_entry(hass)
    second = await missing_entry(hass)
    assert source_issue_id(first.entry_id) != source_issue_id(second.entry_id)
    assert issue(hass, first) is not None and issue(hass, second) is not None
    assert await hass.config_entries.async_remove(first.entry_id)
    assert issue(hass, first) is None
    assert issue(hass, second) is not None
