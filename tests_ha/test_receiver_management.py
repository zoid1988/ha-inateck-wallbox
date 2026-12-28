"""Whole receiver lifecycle; no real receiver, account or device operation."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_registry import RegistryEntryDisabler

from custom_components.inateck_wallbox.const import CONF_RETAINED_FIELDS, DOMAIN
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.source import retained_local_fields
from custom_components.inateck_wallbox.source_policy_flow import settings_snapshot

from .test_cloud import cloud_dependencies as cloud_dependencies  # noqa: PLC0414
from .test_cloud import linked, until
from .test_integration import bridge_id, setup_entry
from .test_modes import cloud_entry
from .test_receiver_replacement import replacement


async def manage(hass, entry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["step_id"] == "receiver_manage"
    return result


async def choose(hass, result, step):
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def detach(hass, entry):
    result = await manage(hass, entry)
    result = await choose(hass, result, "detach_local")
    assert result["step_id"] == "detach_local"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )


@pytest.mark.parametrize(
    "page",
    ["receiver_manage", "edit_source", "replace_existing_source", "detach_local"],
)
async def test_manage_and_cancel_do_not_change_sources_or_settings(
    hass, source, cloud_dependencies, page
):
    entry = await linked(hass, source)
    before = settings_snapshot(entry)
    runtime = entry.runtime_data
    with patch.object(
        runtime.source,
        "async_refresh",
        side_effect=AssertionError("unexpected refresh"),
    ):
        result = await manage(hass, entry)
        if page != "receiver_manage":
            result = await choose(hass, result, page)
        if page == "detach_local":
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {"confirm": False}
            )
            assert result["errors"] == {"base": "detach_confirmation_required"}
        hass.config_entries.flow.async_abort(result["flow_id"])
    assert settings_snapshot(entry) == before and entry.runtime_data is runtime
    assert all(hass.states.get(entity) for entity in source[1].values())
    cloud_dependencies[2].assert_not_called()


async def test_without_origin_detach_is_unavailable_even_with_crafted_confirmation(
    hass, source
):
    entry = await setup_entry(hass, source)
    before = settings_snapshot(entry)
    result = await manage(hass, entry)
    result = await choose(hass, result, "detach_local")
    assert result["step_id"] == "detach_unavailable"
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "detach_local"}
        )
    result = await choose(hass, result, "receiver_manage")
    result = await choose(hass, result, "receiver_cancel")
    assert result["reason"] == "receiver_management_cancelled"
    assert settings_snapshot(entry) == before


async def test_live_receiver_can_be_replaced_without_deleting_old_source(
    hass, source, device_registry, entity_registry, cloud_dependencies
):
    entry = await linked(hass, source)
    old_device, mapping = source
    new, selected = replacement(hass, device_registry, entity_registry, mapping)
    hass.states.async_set(
        selected["total_energy"], "9.876", {"unit_of_measurement": "kWh"}
    )
    energy = bridge_id(entity_registry, entry, "total_energy")
    power = bridge_id(entity_registry, entry, "power")
    old_id = entry.unique_id
    origin = dict(entry.data["origin"])
    energy_registry = entity_registry.async_get(energy).id
    entity_registry.async_update_entity(energy, name="Keep my energy name")
    result = await manage(hass, entry)
    result = await choose(hass, result, "replace_existing_source")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": old_device.id}
    )
    assert result["errors"] == {"base": "choose_different_source"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": new.id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    assert result["step_id"] == "confirm_source_replacement"
    assert result["description_placeholders"]["total_energy"] == "9.876 kWh"
    assert entry.data["source_device_id"] == old_device.id
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["source_device_id"] == new.id and entry.unique_id == old_id
    assert dict(entry.data["origin"]) == origin
    assert device_registry.async_get(old_device.id) is not None
    assert all(
        entity_registry.async_get(entity) is not None for entity in mapping.values()
    )
    assert hass.states.get(mapping["total_energy"]).state == "1.234"
    assert hass.states.get(energy).state == "9.876"
    assert bridge_id(entity_registry, entry, "power") == power
    assert entity_registry.async_get(energy).id == energy_registry
    assert entity_registry.async_get(energy).name == "Keep my energy name"
    cloud_dependencies[2].assert_not_called()


@pytest.mark.parametrize(
    "action", ["edit_source", "replace_existing_source", "detach_local"]
)
@pytest.mark.parametrize("change", ["options", "account", "removed"])
async def test_open_management_cannot_overwrite_a_newer_revision(
    hass, source, cloud_dependencies, action, change
):
    entry = await linked(hass, source)
    result = await manage(hass, entry)
    if change == "options":
        hass.config_entries.async_update_entry(
            entry, options={"data_mode": "local", "user_choice": True}
        )
    elif change == "account":
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "origin": {"synthetic_new_account": True}}
        )
    else:
        await hass.config_entries.async_remove(entry.entry_id)
    before = settings_snapshot(entry)
    result = await choose(hass, result, action)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == (
        "entry_missing" if change == "removed" else "receiver_settings_changed"
    )
    assert settings_snapshot(entry) == before


@pytest.mark.parametrize("change", ["disabled", "claimed", "settings"])
async def test_replacement_checks_again_at_confirmation(
    hass, source, device_registry, entity_registry, cloud_dependencies, change
):
    entry = await linked(hass, source)
    new, selected = replacement(hass, device_registry, entity_registry, source[1])
    result = await manage(hass, entry)
    result = await choose(hass, result, "replace_existing_source")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": new.id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], selected)
    if change == "disabled":
        entity_registry.async_update_entity(
            selected["power"], disabled_by=RegistryEntryDisabler.USER
        )
    elif change == "settings":
        hass.config_entries.async_update_entry(entry, options={"user_choice": True})
    else:
        from pytest_homeassistant.common import MockConfigEntry

        other = MockConfigEntry(
            domain=DOMAIN, data={"backend": "esphome", "source_device_id": new.id}
        )
        other.add_to_hass(hass)
    before = settings_snapshot(entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    if change == "disabled":
        assert result["errors"]["power"] == "mapping_disabled"
    else:
        assert result["reason"] == (
            "already_configured" if change == "claimed" else "receiver_settings_changed"
        )
    assert settings_snapshot(entry) == before


async def test_detach_reload_reattach_preserves_registry_and_upstream(
    hass, source, entity_registry, device_registry, cloud_dependencies
):
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, "receiver_binding": {"synthetic_marker": True}},
        options={"data_mode": "local_preferred", "keep_setting": True},
    )
    await hass.async_block_till_done()
    old_unique = entry.unique_id
    origin = dict(entry.data["origin"])
    roles = (
        "power",
        "total_energy",
        "session_energy",
        "connection",
        "energy_problem",
        "local_status",
    )
    ids = {
        key: entity_registry.async_get_entity_id(
            "binary_sensor" if key in ("connection", "energy_problem") else "sensor",
            DOMAIN,
            entry.entry_id + "_" + key,
        )
        for key in roles
    }
    registries = {
        key: entity_registry.async_get(entity).id for key, entity in ids.items()
    }
    for key, entity in ids.items():
        entity_registry.async_update_entity(entity, name="Keep " + key)
    upstream = {
        entity: entity_registry.async_get(entity).id for entity in source[1].values()
    }
    own_device = dr.async_get(hass).async_get(
        entity_registry.async_get(ids["power"]).device_id
    )
    result = await detach(hass, entry)
    assert result["reason"] == "reconfigure_successful"
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert entry.data["backend"] == "origin" and entry.options["data_mode"] == "cloud"
    assert (
        "source_device_id" not in entry.data
        and "entities" not in entry.data
        and "receiver_binding" not in entry.data
    )
    assert (
        entry.options["cloud_fallback"] is False
        and entry.options["cloud_readings"] is False
    )
    assert entry.options["keep_setting"] is True and entry.unique_id == old_unique
    assert dict(entry.data["origin"]) == origin
    assert entry.runtime_data.source.local is None
    assert device_registry.async_get(own_device.id).via_device_id is None
    assert device_registry.async_get(source[0].id) is not None
    for entity, registry_id in upstream.items():
        assert entity_registry.async_get(entity).id == registry_id
    for key in (
        "total_energy",
        "session_energy",
        "connection",
        "energy_problem",
        "local_status",
    ):
        assert hass.states.get(ids[key]).state == "unavailable"
        assert entity_registry.async_get(ids[key]).id == registries[key]
    assert hass.states.get(ids["power"]).state == "0"
    snapshot = await async_get_config_entry_diagnostics(hass, entry)
    assert snapshot["schema_version"] == 9
    assert snapshot["connection_check"]["local"]["status"] == "not_configured"
    assert snapshot["connection_check"]["retained_local_fields"] == list(
        retained_local_fields(entry)
    )
    assert source[0].id not in json.dumps(snapshot)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    for key in ("total_energy", "connection", "local_status"):
        assert hass.states.get(ids[key]).state == "unavailable"
        assert entity_registry.async_get(ids[key]).id == registries[key]
    hass.states.async_set(
        source[1]["total_energy"], "1.345", {"unit_of_measurement": "kWh"}
    )
    await hass.async_block_till_done()
    assert hass.states.get(ids["total_energy"]).state == "unavailable"
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": source[0].id}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], source[1]
    )
    result = await choose(hass, result, "confirm_local_attachment")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert CONF_RETAINED_FIELDS not in entry.data
    assert (
        entry.options["data_mode"] == "local_preferred"
        and entry.options["cloud_fallback"] is False
    )
    assert hass.states.get(ids["total_energy"]).state == "1.345"
    for key, entity in ids.items():
        assert entity_registry.async_get(entity).id == registries[key]
        assert entity_registry.async_get(entity).name == "Keep " + key
    assert entry.runtime_data.cloud._task is None


@pytest.mark.parametrize("phase", ["menu", "confirmation"])
async def test_detach_cancellation_and_changed_confirmation_do_not_mutate(
    hass, source, cloud_dependencies, phase
):
    entry = await linked(hass, source)
    result = await manage(hass, entry)
    if phase == "confirmation":
        result = await choose(hass, result, "detach_local")
        hass.config_entries.async_update_entry(entry, options={"keep_new": True})
        before = settings_snapshot(entry)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"confirm": True}
        )
        assert result["reason"] == "receiver_settings_changed"
    else:
        before = settings_snapshot(entry)
        result = await choose(hass, result, "receiver_cancel")
        assert result["reason"] == "receiver_management_cancelled"
    assert settings_snapshot(entry) == before


@pytest.mark.parametrize(
    "saved",
    [
        None,
        "total_energy",
        [
            "total_energy",
            "control_start",
            "PRIVATE-UNKNOWN",
            {"token": "PRIVATE"},
            "local_status",
            "total_energy",
        ],
    ],
)
async def test_retained_roles_are_bounded_and_never_advertise_controls(
    hass, cloud_dependencies, saved
):
    entry = await cloud_entry(hass)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_RETAINED_FIELDS: saved}
    )
    await hass.async_block_till_done()
    expected = ("total_energy", "local_status") if isinstance(saved, list) else ()
    assert retained_local_fields(entry) == expected
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert report["connection_check"]["retained_local_fields"] == list(expected)
    assert "PRIVATE" not in json.dumps(report)
    assert "control_start" not in entry.runtime_data.source.fields


async def test_unchanged_edit_reloads_through_owned_callback(hass, source):
    entry = await setup_entry(hass, source)
    runtime = entry.runtime_data
    result = await manage(hass, entry)
    result = await choose(hass, result, "edit_source")
    with patch("homeassistant.config_entries.report_usage") as reports:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], source[1]
        )
        await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.runtime_data is not runtime
    assert not any(
        call.args and "has an update listener and should use it" in call.args[0]
        for call in reports.call_args_list
    )
    # A callback kept from the retired runtime cannot reload its replacement.
    with patch.object(hass.config_entries, "async_schedule_reload") as schedule:
        runtime.request_reload()
        schedule.assert_not_called()


def test_management_actions_are_translated():
    root = (
        Path(__file__).resolve().parents[1]
        / "custom_components/inateck_wallbox/translations"
    )
    for language in ("de", "en"):
        steps = json.loads((root / (language + ".json")).read_text())["config"]["step"]
        assert set(steps["receiver_manage"]["menu_options"]) == {
            "edit_source",
            "replace_existing_source",
            "detach_local",
            "receiver_cancel",
        }
        assert set(steps["detach_local"]["data"]) == {"confirm"}
        assert "https://" not in steps["detach_local"]["description"]


async def test_detached_history_is_independent_of_later_upstream_removal(
    hass, source, entity_registry, device_registry, cloud_dependencies
):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.inateck_wallbox.source_issue import source_issue_id

    entry = await linked(hass, source)
    energy = bridge_id(entity_registry, entry, "total_energy")
    registry_id = entity_registry.async_get(energy).id
    own_device = entity_registry.async_get(energy).device_id
    await detach(hass, entry)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    device_registry.async_remove_device(source[0].id)
    await hass.async_block_till_done()
    assert device_registry.async_get(own_device) is not None
    assert entity_registry.async_get(energy).id == registry_id
    assert hass.states.get(energy).state == "unavailable"
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, source_issue_id(entry.entry_id))
        is None
    )
    assert entry.runtime_data.source.local is None


async def test_detachment_keeps_user_disabled_energy_preference(
    hass, source, entity_registry, cloud_dependencies
):
    entry = await linked(hass, source)
    energy = bridge_id(entity_registry, entry, "total_energy")
    original_id = entity_registry.async_get(energy).id
    entity_registry.async_update_entity(
        energy, disabled_by=RegistryEntryDisabler.USER, name="Keep disabled history"
    )
    await hass.async_block_till_done()
    await detach(hass, entry)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    saved = entity_registry.async_get(energy)
    assert saved.id == original_id and saved.name == "Keep disabled history"
    assert saved.disabled_by is RegistryEntryDisabler.USER
    state = hass.states.get(energy)
    assert state is None or state.state == "unavailable"
