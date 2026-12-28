"""Transactional source selection and explicit cloud-to-local attachment."""

import json
from pathlib import Path
from string import Formatter
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.entity_registry import RegistryEntryDisabler
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.source_policy_flow import settings_snapshot

from .test_cloud import cloud_dependencies as cloud_dependencies  # noqa: PLC0414
from .test_cloud import linked, until
from .test_integration import bridge_id, setup_entry
from .test_modes import cloud_entry


async def choose(hass, result, step, *, config=False):
    manager = hass.config_entries.flow if config else hass.config_entries.options
    return await manager.async_configure(result["flow_id"], {"next_step_id": step})


async def proposal(hass, entry, mode="local_preferred", fallback=False):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await choose(hass, result, "data_source")
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"data_mode": mode, "cloud_fallback": fallback}
    )


async def attachment(hass, entry, source):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": source[0].id}
    )
    return await hass.config_entries.flow.async_configure(result["flow_id"], source[1])


@pytest.mark.parametrize(
    "mode,fallback,observer,step",
    [
        ("local", False, False, "local"),
        ("local", True, False, "local"),
        ("local", False, True, "local_observer"),
        ("local_preferred", False, False, "preferred"),
        ("local_preferred", True, False, "fallback"),
        ("cloud", True, False, "cloud"),
    ],
)
async def test_review_edit_recheck_cancel_never_applies_or_refreshes(
    hass, source, cloud_dependencies, mode, fallback, observer, step
):
    entry = await linked(hass, source)
    if observer:
        hass.config_entries.async_update_entry(entry, options={"cloud_readings": True})
        await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
        await hass.async_block_till_done()
    runtime = entry.runtime_data
    before = settings_snapshot(entry)
    with (
        patch.object(
            runtime.source,
            "async_refresh",
            new=AsyncMock(side_effect=AssertionError("preview refreshed")),
        ),
        patch.object(
            runtime.cloud,
            "async_apply",
            new=AsyncMock(side_effect=AssertionError("preview applied")),
        ),
    ):
        result = await proposal(hass, entry, mode, fallback)
        assert result["step_id"] == "source_review_" + step
        assert result["description_placeholders"]["required_available"] == "2"
        result = await choose(hass, result, "source_policy_review")
        assert result["step_id"] == "source_review_" + step
        result = await choose(hass, result, "data_source")
        assert result["step_id"] == "data_source"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"data_mode": mode, "cloud_fallback": fallback}
        )
        assert result["step_id"] == "source_review_" + step
        result = await choose(hass, result, "cancel_source_policy")
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "source_policy_cancelled"
    assert settings_snapshot(entry) == before
    assert entry.runtime_data is runtime


@pytest.mark.parametrize(
    "action", ["apply_source_policy", "source_policy_review", "data_source"]
)
@pytest.mark.parametrize("change", ["options", "account", "receiver"])
async def test_concurrent_saved_change_aborts_old_proposal(
    hass, source, cloud_dependencies, action, change
):
    entry = await linked(hass, source)
    result = await proposal(hass, entry)
    if change == "options":
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "new_setting": True}
        )
    elif change == "account":
        hass.config_entries.async_update_entry(
            entry,
            data={
                **entry.data,
                "origin": {
                    **entry.data["origin"],
                    "token": "synthetic-changed-during-preview",
                },
            },
        )
    else:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "source_device_id": "synthetic-other-node"}
        )
    current = settings_snapshot(entry)
    result = await choose(hass, result, action)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "source_settings_changed"
    assert settings_snapshot(entry) == current


async def test_apply_source_modes_preserves_entity_names_energy_and_permissions(
    hass, source, entity_registry, cloud_dependencies
):
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        options={"retained_setting": "synthetic-choice", "control_enabled": False},
    )
    await hass.async_block_till_done()
    power = bridge_id(entity_registry, entry, "power")
    total = bridge_id(entity_registry, entry, "total_energy")
    original_id = entry.unique_id
    registry_id = entity_registry.async_get(power).id
    entity_registry.async_update_entity(power, name="Synthetic custom name")
    result = await proposal(hass, entry, "cloud", True)
    assert entry.options.get("data_mode") is None
    result = await choose(hass, result, "apply_source_policy")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert (
        entry.options["data_mode"] == "cloud"
        and entry.options["cloud_fallback"] is False
    )
    assert entry.options["cloud_readings"] is False
    assert hass.states.get(total).state == "unavailable"
    result = await proposal(hass, entry)
    result = await choose(hass, result, "apply_source_policy")
    await hass.async_block_till_done()
    assert hass.states.get(total).state == "1.234"
    assert entry.unique_id == original_id
    assert bridge_id(entity_registry, entry, "power") == power
    assert entity_registry.async_get(power).id == registry_id
    assert entity_registry.async_get(power).name == "Synthetic custom name"
    assert (
        entry.options["retained_setting"] == "synthetic-choice"
        and entry.options["control_enabled"] is False
    )
    assert entry.runtime_data.cloud._task is None


async def test_unchanged_apply_retries_reads_once_but_preview_does_not(hass, source):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        options={
            "data_mode": "local_preferred",
            "cloud_fallback": False,
            "cloud_readings": False,
        },
    )
    await hass.async_block_till_done()
    runtime = entry.runtime_data
    with patch.object(
        runtime.source,
        "async_refresh",
        new=AsyncMock(wraps=runtime.source.async_refresh),
    ) as refresh:
        result = await proposal(hass, entry)
        refresh.assert_not_called()
        result = await choose(hass, result, "source_policy_review")
        refresh.assert_not_called()
        result = await choose(hass, result, "apply_source_policy")
        refresh.assert_awaited_once_with(force=True)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_removed_entry_and_unloaded_entry_are_not_restarted(hass, source):
    entry = await setup_entry(hass, source)
    assert await hass.config_entries.async_unload(entry.entry_id)
    result = await proposal(hass, entry)
    assert result["description_placeholders"]["required_available"] == "0"
    result = await choose(hass, result, "apply_source_policy")
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    result = await proposal(hass, entry)
    await hass.config_entries.async_remove(entry.entry_id)
    result = await choose(hass, result, "apply_source_policy")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "check_entry_removed"


@pytest.mark.parametrize("phase", ["review", "confirm"])
async def test_attachment_cancel_keeps_working_cloud_and_no_new_entry(
    hass, source, cloud_dependencies, phase
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    before = settings_snapshot(entry)
    runtime = entry.runtime_data
    result = await attachment(hass, entry, source)
    assert result["step_id"] == "attachment_review"
    assert result["description_placeholders"]["power"] == "1500 W"
    result = await choose(hass, result, "entities", config=True)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], source[1]
    )
    if phase == "confirm":
        result = await choose(hass, result, "confirm_local_attachment", config=True)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"confirm": False}
        )
        assert result["errors"] == {"base": "attachment_confirmation_required"}
    hass.config_entries.flow.async_abort(result["flow_id"])
    assert settings_snapshot(entry) == before
    assert entry.runtime_data is runtime
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert runtime.cloud._task is not None


async def test_confirmed_attachment_turns_fallback_off_and_preserves_cloud_identity(
    hass, source, entity_registry, cloud_dependencies
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    hass.config_entries.async_update_entry(
        entry,
        options={
            "data_mode": "cloud",
            "cloud_fallback": True,
            "cloud_readings": True,
            "retained_setting": True,
        },
    )
    await hass.async_block_till_done()
    original_id = entry.unique_id
    power = bridge_id(entity_registry, entry, "power")
    registry_id = entity_registry.async_get(power).id
    origin = dict(entry.data["origin"])
    entity_registry.async_update_entity(power, name="Keep my name")
    result = await attachment(hass, entry, source)
    result = await choose(hass, result, "confirm_local_attachment", config=True)
    assert entry.data["backend"] == "origin"
    with patch("homeassistant.config_entries.report_usage") as report_usage:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"confirm": True}
        )
        assert (
            result["type"] is FlowResultType.ABORT
            and result["reason"] == "reconfigure_successful"
        )
        await hass.async_block_till_done()
        assert not any(
            call.args and "has an update listener and should use it" in call.args[0]
            for call in report_usage.call_args_list
        )
    assert entry.data["backend"] == "esphome"
    assert entry.options["data_mode"] == "local_preferred"
    assert (
        entry.options["cloud_fallback"] is False
        and entry.options["cloud_readings"] is False
    )
    assert entry.options["retained_setting"] is True
    assert entry.unique_id == original_id and dict(entry.data["origin"]) == origin
    assert bridge_id(entity_registry, entry, "power") == power
    assert (
        entity_registry.async_get(power).id == registry_id
        and entity_registry.async_get(power).name == "Keep my name"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )
    assert entry.runtime_data.cloud._task is None
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


@pytest.mark.parametrize(
    "change,reason",
    [
        ("disabled", "mapping_disabled"),
        ("unit", "mapping_unit_power"),
        ("changed", "attachment_changed"),
        ("claimed", "already_configured"),
        ("removed", "entry_missing"),
    ],
)
async def test_attachment_revalidates_before_final_confirmation(
    hass, source, entity_registry, cloud_dependencies, change, reason
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    result = await attachment(hass, entry, source)
    result = await choose(hass, result, "confirm_local_attachment", config=True)
    if change == "disabled":
        entity_registry.async_update_entity(
            source[1]["power"], disabled_by=RegistryEntryDisabler.USER
        )
    elif change == "unit":
        hass.states.async_set(source[1]["power"], "12", {"unit_of_measurement": "V"})
    elif change == "changed":
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "different_setting": True}
        )
    elif change == "claimed":
        other = MockConfigEntry(
            domain=DOMAIN, data={"backend": "esphome", "source_device_id": source[0].id}
        )
        other.add_to_hass(hass)
    else:
        await hass.config_entries.async_remove(entry.entry_id)
    before = settings_snapshot(entry)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    if change in ("disabled", "unit"):
        assert result["type"] is FlowResultType.FORM
        assert result["errors"]["power"] == reason
    else:
        assert result["type"] is FlowResultType.ABORT and result["reason"] == reason
    assert settings_snapshot(entry) == before
    assert entry.data["backend"] == "origin"


def test_source_policy_and_attachment_texts_match_both_languages():
    root = (
        Path(__file__).resolve().parents[1]
        / "custom_components/inateck_wallbox/translations"
    )
    for language in ("de", "en"):
        value = json.loads((root / (language + ".json")).read_text())
        for code in ("local", "local_observer", "preferred", "fallback", "cloud"):
            step = value["options"]["step"]["source_review_" + code]
            assert set(step["menu_options"]) == {
                "apply_source_policy",
                "data_source",
                "source_policy_review",
                "cancel_source_policy",
            }
            fields = {
                field
                for _, field, _, _ in Formatter().parse(step["description"])
                if field
            }
            assert fields == {
                "required_available",
                "optional_available",
                "optional_assigned",
            }
            assert "https://" not in step["description"]
        confirm = value["config"]["step"]["confirm_local_attachment"]
        assert set(confirm["data"]) == {"confirm"}
        assert set(value["config"]["step"]["attachment_review"]["menu_options"]) == {
            "confirm_local_attachment",
            "entities",
            "local",
            "attachment_review",
        }
