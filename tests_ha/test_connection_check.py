"""Whole read-only troubleshooting journeys using existing HA fixtures."""

import json
from datetime import timedelta
from pathlib import Path
from string import Formatter
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.entity_registry import RegistryEntryDisabler
from homeassistant.util import dt as dt_util

from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.health import (
    CLOUD_STATUSES,
    ENERGY_CHECKS,
    LOCAL_CHECKS,
    connection_report,
)
from custom_components.inateck_wallbox.origin_flow import OriginOptionsFlow

from .test_integration import setup_entry
from .test_local_availability import health_source as health_source  # noqa: PLC0414
from .test_local_availability import republish


async def choose(hass, result, step):
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def open_check(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "connection_check" in result["menu_options"]
    return await choose(hass, result, "connection_check")


async def test_whole_journey_is_passive_and_matches_download(hass, source):
    entry = await setup_entry(hass, source)
    runtime = entry.runtime_data
    before = (
        dict(entry.data),
        dict(entry.options),
        len(hass.config_entries.async_entries()),
    )
    with (
        patch.object(
            runtime.source,
            "async_refresh",
            new=AsyncMock(side_effect=AssertionError("refresh")),
        ),
        patch.object(
            runtime.cloud,
            "async_apply",
            new=AsyncMock(side_effect=AssertionError("cloud apply")),
        ),
        patch.object(
            runtime.source.local,
            "async_subscribe",
            side_effect=AssertionError("subscription"),
        ),
    ):
        result = await open_check(hass, entry)
        assert result["step_id"] == "check_active_local"
        assert result["description_placeholders"]["required_available"] == "2"
        for page, expected in (
            ("check_local", "check_local_freshness_unmonitored"),
            ("check_cloud", "check_cloud_disabled"),
            ("check_energy", "check_energy_reported_problem"),
            ("check_fields", "check_fields"),
        ):
            result = await choose(hass, result, page)
            assert (
                result["type"] is FlowResultType.MENU and result["step_id"] == expected
            )
            result = await choose(hass, result, page)
            assert result["step_id"] == expected
            result = await choose(hass, result, "connection_check")
        result = await choose(hass, result, "init")
        assert result["step_id"] == "init"
        hass.config_entries.options.async_abort(result["flow_id"])
        diagnostic = await async_get_config_entry_diagnostics(hass, entry)
        assert diagnostic["schema_version"] == 8
        assert diagnostic["connection_check"] == connection_report(hass, entry)
    assert (
        dict(entry.data),
        dict(entry.options),
        len(hass.config_entries.async_entries()),
    ) == before
    encoded = json.dumps(diagnostic["connection_check"])
    for private in (
        entry.entry_id,
        entry.title,
        source[0].id,
        *source[1].values(),
        "1500",
        "394.7",
    ):
        assert private not in encoded


@pytest.mark.parametrize(
    "key,value,expected",
    [
        ("receiver_connection", "off", "receiver_unavailable"),
        ("receiver_confirmed", "off", "receiver_unconfirmed"),
        ("connection", "off", "wallbox_disconnected"),
        ("connection", "unknown", "connection_unknown"),
        ("reply_age", "61", "stale"),
        ("reply_age", "-1", "freshness_unknown"),
        ("power", "unavailable", "source_unavailable"),
    ],
)
async def test_fault_recheck_and_recovery(hass, health_source, key, value, expected):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    result = await open_check(hass, entry)
    result = await choose(hass, result, "check_local")
    assert result["step_id"] == "check_local_receiving"
    old = hass.states.get(mapping[key])
    hass.states.async_set(old.entity_id, value, dict(old.attributes))
    await hass.async_block_till_done()
    result = await choose(hass, result, "check_local")
    assert result["step_id"] == "check_local_" + expected
    assert connection_report(hass, entry)["required_available"] < 2
    hass.states.async_set(old.entity_id, old.state, dict(old.attributes))
    await hass.async_block_till_done()
    await republish(hass, entry, mapping)
    result = await choose(hass, result, "check_local")
    assert result["step_id"] == "check_local_receiving"


async def test_frozen_reply_age_is_not_freshened_by_rechecking(hass, health_source):
    entry = await setup_entry(hass, health_source)
    result = await open_check(hass, entry)
    result = await choose(hass, result, "check_local")
    reported = hass.states.get(health_source[1]["reply_age"]).last_reported
    with patch(
        "homeassistant.util.dt.utcnow",
        return_value=dt_util.utcnow() + timedelta(seconds=70),
    ):
        result = await choose(hass, result, "check_local")
        assert result["step_id"] == "check_local_stale"
        assert connection_report(hass, entry)["active_source"] == "none"
    assert hass.states.get(health_source[1]["reply_age"]).last_reported == reported


@pytest.mark.parametrize(
    "change,expected",
    [
        ("disabled", "disabled"),
        ("deleted", "missing"),
        ("reused", "missing"),
        ("unit", "invalid_unit"),
        ("nonfinite", "invalid_value"),
        ("restored", "unavailable"),
    ],
)
async def test_field_coverage_rejects_bad_sources(
    hass, source, entity_registry, change, expected
):
    entry = await setup_entry(hass, source)
    mapping = source[1]
    old = hass.states.get(mapping["power"])
    if change == "disabled":
        entity_registry.async_update_entity(
            old.entity_id, disabled_by=RegistryEntryDisabler.USER
        )
    elif change in ("deleted", "reused"):
        entity_registry.async_remove(old.entity_id)
        hass.states.async_remove(old.entity_id)
        if change == "reused":
            entity = entity_registry.async_get_or_create(
                "sensor",
                "esphome",
                "new-synthetic-power",
                object_id_base="synthetic_reuse",
                device_id=source[0].id,
                config_entry=hass.config_entries.async_get_entry(
                    source[0].config_entry_id
                ),
            )
            entity_registry.async_update_entity(
                entity.entity_id, new_entity_id=old.entity_id
            )
    else:
        attributes = dict(old.attributes)
        if change == "unit":
            attributes["unit_of_measurement"] = "V"
        if change == "restored":
            attributes["restored"] = True
        hass.states.async_set(
            old.entity_id, "nan" if change == "nonfinite" else old.state, attributes
        )
    await hass.async_block_till_done()
    report = connection_report(hass, entry)
    assert report["local"]["fields"]["power"] == expected
    assert report["field_counts"][expected] >= 1
    assert report["required_available"] == 1
    result = await open_check(hass, entry)
    result = await choose(hass, result, "check_fields")
    assert result["description_placeholders"]["field_power"] == (
        "?" if expected == "unavailable" else "⚠"
    )
    assert sum(report["field_counts"].values()) == 14


async def test_registry_rename_is_followed_without_claiming_replacement(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    old = source[1]["power"]
    state = hass.states.get(old)
    entity_registry.async_update_entity(old, new_entity_id="sensor.renamed_check_power")
    hass.states.async_remove(old)
    hass.states.async_set(
        "sensor.renamed_check_power", state.state, dict(state.attributes)
    )
    await hass.async_block_till_done()
    assert connection_report(hass, entry)["local"]["fields"]["power"] == "available"


@pytest.mark.parametrize("status", CLOUD_STATUSES)
async def test_cloud_reasons_are_bounded_and_do_not_retry(hass, source, status):
    entry = await setup_entry(hass, source)
    cloud = entry.runtime_data.cloud
    cloud.status = status
    cloud.broker_connected = True
    with (
        patch.object(cloud, "value", return_value=False),
        patch.object(
            cloud, "async_apply", new=AsyncMock(side_effect=AssertionError("retry"))
        ),
    ):
        report = connection_report(hass, entry)
        expected = "no_device_data" if status == "receiving" else status
        assert report["cloud"]["status"] == expected
        assert report["cloud"]["fresh"] is False
        result = await open_check(hass, entry)
        result = await choose(hass, result, "check_cloud")
        assert result["step_id"] == "check_cloud_" + expected


async def test_cloud_freshness_and_unknown_text_are_separate(hass, source):
    entry = await setup_entry(hass, source)
    cloud = entry.runtime_data.cloud
    cloud.status = "receiving"
    with patch.object(cloud, "value", return_value=True):
        assert connection_report(hass, entry)["cloud"]["status"] == "receiving"
    cloud.status = "SYNTHETIC-PRIVATE-[secret](invalid)"
    report = connection_report(hass, entry)
    assert report["cloud"]["status"] == "unknown"
    assert "SYNTHETIC-PRIVATE" not in json.dumps(report)


@pytest.mark.parametrize("lifecycle", ["unloaded", "setup_error", "removed"])
async def test_check_survives_stopped_or_removed_entry(hass, source, lifecycle):
    entry = await setup_entry(hass, source)
    result = await open_check(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    if lifecycle == "setup_error":
        entry._async_set_state(hass, ConfigEntryState.SETUP_ERROR, None)
    if lifecycle == "removed":
        await hass.config_entries.async_remove(entry.entry_id)
        result = await choose(hass, result, "connection_check")
        assert result["type"] is FlowResultType.ABORT
        return
    result = await choose(hass, result, "connection_check")
    assert result["step_id"] == "check_active_stopped"
    report = connection_report(hass, entry)
    assert report["runtime_available"] is False
    assert report["local"]["status"] == "not_running"
    assert report["cloud"]["status"] == "not_running"
    assert report["required_available"] == 0
    assert report["energy"] == "unknown"
    assert set(report["local"]["fields"].values()) <= {"not_running", "unassigned"}


def test_native_pages_have_bilingual_advice_and_handlers():
    root = (
        Path(__file__).resolve().parents[1]
        / "custom_components/inateck_wallbox/translations"
    )
    expected = {
        *(f"check_active_{k}" for k in ("local", "cloud", "none", "stopped")),
        *(f"check_local_{k}" for k in LOCAL_CHECKS),
        *(f"check_cloud_{k}" for k in (*CLOUD_STATUSES, "not_running")),
        *(f"check_energy_{k}" for k in ENERGY_CHECKS),
        "check_fields",
    }
    texts = []
    for language in ("de", "en"):
        steps = json.loads((root / (language + ".json")).read_text())["options"]["step"]
        texts.append(steps)
        for step in expected:
            assert steps[step]["description"] and steps[step]["menu_options"]
            assert "https://" not in steps[step]["description"]
            assert hasattr(OriginOptionsFlow, "async_step_" + step)
        assert set(steps["check_fields"]["menu_options"]) == {
            "check_fields",
            "connection_check",
        }
    for step in expected:
        fields = [
            {
                field
                for _, field, _, _ in Formatter().parse(t[step]["description"])
                if field
            }
            for t in texts
        ]
        assert fields[0] == fields[1]


@pytest.mark.parametrize(
    "state,expected",
    [
        (None, "not_configured"),
        ("unavailable", "unknown"),
        ("on", "reported_problem"),
        ("off", "no_problem_reported"),
    ],
)
async def test_energy_quality_is_independent_of_primary_measurements(
    hass, source, state, expected
):
    device, mapping = source
    selected = dict(mapping)
    if state is None:
        selected.pop("energy_problem")
    else:
        hass.states.async_set(mapping["energy_problem"], state)
    entry = await setup_entry(hass, (device, selected))
    report = connection_report(hass, entry)
    assert report["energy"] == expected
    assert report["active_source"] == "local"
    result = await open_check(hass, entry)
    result = await choose(hass, result, "check_energy")
    assert result["step_id"] == "check_energy_" + expected
    assert hass.states.get(mapping["total_energy"]).state == "1.234"


async def test_cloud_only_setup_is_not_mistaken_for_missing_local_hardware(hass):
    from pytest_homeassistant.common import MockConfigEntry

    entry = MockConfigEntry(
        domain="inateck_wallbox",
        data={"backend": "origin"},
        options={"data_mode": "cloud"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    report = connection_report(hass, entry)
    assert report["local"]["status"] == "not_configured"
    assert report["energy"] == "not_configured"
    assert report["optional_assigned"] == 0
    assert report["cloud"]["status"] == "setup_required"
    result = await open_check(hass, entry)
    assert result["step_id"] == "check_active_none"
    cloud = entry.runtime_data.cloud
    with patch.object(cloud, "value", return_value=True):
        cloud.status = "receiving"
        result = await choose(hass, result, "connection_check")
        assert result["step_id"] == "check_active_cloud"
    result = await choose(hass, result, "check_local")
    assert result["step_id"] == "check_local_not_configured"


async def test_back_to_options_after_entry_removal_does_not_resurrect_it(hass, source):
    entry = await setup_entry(hass, source)
    result = await open_check(hass, entry)
    await hass.config_entries.async_remove(entry.entry_id)
    result = await choose(hass, result, "init")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "check_entry_removed"
    assert hass.config_entries.async_get_entry(entry.entry_id) is None
