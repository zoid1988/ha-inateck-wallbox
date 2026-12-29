"""Exercise missing/frozen telemetry and recovery in real HA fixtures, without I/O."""

import json
from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.inateck_wallbox import RECOVERY_CHECKPOINTS
from custom_components.inateck_wallbox.const import FIELDS_BY_KEY
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.source import suggested_mapping

from .test_cloud import cloud_dependencies as cloud_dependencies  # noqa: PLC0414 - pytest fixture re-export
from .test_cloud import linked, until
from .test_integration import bridge_id, setup_entry


@pytest.fixture
def health_source(hass, source, entity_registry):
    device, old_mapping = source
    mapping = dict(old_mapping)
    parent = hass.config_entries.async_get_entry(device.config_entry_id)
    for key, value in (
        ("receiver_connection", "on"),
        ("receiver_confirmed", "on"),
        ("reply_age", "0"),
    ):
        field = FIELDS_BY_KEY[key]
        entity = entity_registry.async_get_or_create(
            field.domain,
            "esphome",
            "fixture_" + key,
            object_id_base="synthetic_" + key,
            device_id=device.id,
            config_entry=parent,
            original_name=field.original_name,
        )
        hass.states.async_set(
            entity.entity_id, value, {"unit_of_measurement": "s"} if field.unit else {}
        )
        mapping[key] = entity.entity_id
    return device, mapping


async def republish(hass, entry, mapping, keys=("status", "power", "total_energy")):
    for key in keys:
        state = hass.states.get(mapping[key])
        hass.states.async_set(state.entity_id, state.state, dict(state.attributes))
    await entry.runtime_data.source.async_refresh()
    await hass.async_block_till_done()


async def test_optional_health_sources_are_suggested_and_legacy_setup_still_works(
    hass, health_source, entity_registry
):
    device, mapping = health_source
    assert suggested_mapping(hass, device.id) == mapping
    entry = await setup_entry(hass, health_source)
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "receiving"
    )
    assert entry.runtime_data.source.local.reply_age() is not None


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("receiver_connection", "off", "receiver_unavailable"),
        ("receiver_connection", "unavailable", "receiver_unavailable"),
        ("receiver_confirmed", "off", "receiver_unconfirmed"),
        ("receiver_confirmed", "unknown", "receiver_unconfirmed"),
        ("connection", "off", "wallbox_disconnected"),
        ("connection", "unavailable", "connection_unknown"),
        ("reply_age", "61", "stale"),
    ],
)
async def test_faults_hide_measurements_without_replacing_with_zero(
    hass, health_source, entity_registry, key, value, expected
):
    entry = await setup_entry(hass, health_source)
    _, mapping = health_source
    old = hass.states.get(mapping[key])
    hass.states.async_set(mapping[key], value, dict(old.attributes))
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == expected
    )
    for field in ("power", "status", "total_energy"):
        assert (
            hass.states.get(bridge_id(entity_registry, entry, field)).state
            == "unavailable"
        )
    assert hass.states.get(mapping["power"]).state == "1.5"
    assert hass.states.get(mapping["total_energy"]).state == "1.234"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "energy_problem")).state
        == "on"
    )
    assert set(hass.services.async_services().get("inateck_wallbox", {})) <= {
        "export_journal"
    }


@pytest.mark.parametrize(
    ("value", "attributes"),
    [
        ("nan", {"unit_of_measurement": "s"}),
        ("inf", {"unit_of_measurement": "s"}),
        ("-1", {"unit_of_measurement": "s"}),
        ("0", {"unit_of_measurement": "W"}),
        ("0", {"unit_of_measurement": "s", "restored": True}),
    ],
)
async def test_invalid_freshness_is_not_healthy(
    hass, health_source, entity_registry, value, attributes
):
    entry = await setup_entry(hass, health_source)
    hass.states.async_set(health_source[1]["reply_age"], value, attributes)
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "freshness_unknown"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )


async def test_frozen_age_expires_without_a_state_change(
    hass, health_source, entity_registry, freezer
):
    entry = await setup_entry(hass, health_source)
    age = hass.states.get(health_source[1]["reply_age"])
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert age.state == "0"  # Deliberately frozen source; API/BLE still say on.
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "stale"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )


async def test_unchanged_reports_refresh_age_without_measurement_changes(
    hass, health_source, entity_registry, freezer
):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    first = hass.states.get(mapping["reply_age"]).last_changed
    for _ in range(3):
        freezer.tick(timedelta(seconds=30))
        hass.states.async_set(mapping["reply_age"], "0", {"unit_of_measurement": "s"})
        await entry.runtime_data.source.async_refresh()
        await hass.async_block_till_done()
    assert hass.states.get(mapping["reply_age"]).last_changed == first
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "receiving"
    )


async def test_reconnect_requires_new_reports_for_each_measurement(
    hass, health_source, entity_registry, freezer
):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    hass.states.async_set(mapping["connection"], "off")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(mapping["connection"], "on")
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "waiting_for_data"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    await republish(hass, entry, mapping, ("status", "power"))
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "receiving"
    )
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "unavailable"
    )
    await republish(hass, entry, mapping, ("total_energy",))
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )


async def test_rapid_disconnect_cannot_revalidate_cached_values(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    hass.states.async_set(source[1]["connection"], "off")
    hass.states.async_set(source[1]["connection"], "on")
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    await republish(hass, entry, source[1])
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"


async def test_reports_queued_before_reconnect_do_not_pass_recovery_barrier(
    hass, source, entity_registry, freezer
):
    entry = await setup_entry(hass, source)
    hass.states.async_set(source[1]["connection"], "off")
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(source[1]["power"], "2.5", {"unit_of_measurement": "kW"})
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(source[1]["connection"], "on")
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    await republish(hass, entry, source[1])
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "2500.0"


async def test_no_age_diagnostic_does_not_invent_freshness(
    hass, source, entity_registry, freezer
):
    entry = await setup_entry(hass, source)
    freezer.tick(timedelta(hours=2))
    await entry.runtime_data.source.async_refresh()
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "freshness_unmonitored"
    )
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"


async def test_diagnostics_explain_local_failure_without_private_values(
    hass, health_source
):
    entry = await setup_entry(hass, health_source)
    hass.states.async_set(health_source[1]["receiver_confirmed"], "off")
    await hass.async_block_till_done()
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert report["schema_version"] == 9
    assert report["local_status"] == "receiver_unconfirmed"
    encoded = json.dumps(report)
    for private in (entry.entry_id, health_source[0].id, *health_source[1].values()):
        assert private not in encoded


async def test_reload_does_not_promote_cached_values_after_reconnect(
    hass, health_source, entity_registry
):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    for state in ("off", "on"):
        hass.states.async_set(mapping["connection"], state)
        await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    await republish(hass, entry, mapping)
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"


async def test_age_boundary_and_future_reports_fail_conservatively(
    hass, health_source, entity_registry, freezer
):
    entry = await setup_entry(hass, health_source)
    freezer.move_to(
        hass.states.get(health_source[1]["reply_age"]).last_reported
        + timedelta(seconds=60)
    )
    await entry.runtime_data.source.async_refresh()
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "receiving"
    )
    freezer.move_to(dt_util.utcnow() - timedelta(seconds=61))
    await entry.runtime_data.source.async_refresh()
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "freshness_unknown"
    )


async def test_link_change_while_unloaded_cannot_promote_old_cache(
    hass, source, entity_registry, freezer
):
    entry = await setup_entry(hass, source)
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(source[1]["connection"], "off")
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(source[1]["connection"], "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    await republish(hass, entry, source[1])
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"
    assert RECOVERY_CHECKPOINTS not in hass.data
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert RECOVERY_CHECKPOINTS not in hass.data


async def test_reply_age_duration_units_are_converted(
    hass, health_source, entity_registry
):
    entry = await setup_entry(hass, health_source)
    hass.states.async_set(
        health_source[1]["reply_age"], "61000", {"unit_of_measurement": "ms"}
    )
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "stale"
    )


@pytest.mark.parametrize("fallback", [False, True])
async def test_stale_local_data_obeys_explicit_cloud_permission(
    hass, health_source, entity_registry, cloud_dependencies, fallback
):
    client, _broker, factory = cloud_dependencies
    entry = await linked(hass, health_source)
    chosen = entry.runtime_data.source
    clock = [100.0]
    chosen._now = lambda: clock[0]
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred", "cloud_fallback": fallback}
    )
    await hass.async_block_till_done()
    hass.states.async_set(
        health_source[1]["reply_age"], "61", {"unit_of_measurement": "s"}
    )
    await hass.async_block_till_done()
    clock[0] = 131
    await chosen.async_refresh()
    if fallback:
        await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "local_status")).state
        == "stale"
    )
    assert hass.states.get(
        bridge_id(entity_registry, entry, "active_source")
    ).state == ("cloud" if fallback else "none")
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == (
        "0" if fallback else "unavailable"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "unavailable"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "energy_problem")).state
        == "on"
    )
    if not fallback:
        factory.assert_not_called()
        client.async_profile.assert_not_awaited()


@pytest.mark.parametrize(
    ("value", "attributes"),
    [
        ("61", {"unit_of_measurement": "s"}),
        ("61000", {"unit_of_measurement": "ms"}),
        ("unavailable", {"unit_of_measurement": "s"}),
        ("unknown", {"unit_of_measurement": "s"}),
        ("nan", {"unit_of_measurement": "s"}),
        ("-1", {"unit_of_measurement": "s"}),
        ("0", {"unit_of_measurement": "W"}),
        ("0", {"unit_of_measurement": "s", "restored": True}),
    ],
)
async def test_queued_freshness_fault_cannot_release_pre_recovery_measurements(
    hass, health_source, entity_registry, freezer, value, attributes
):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(mapping["reply_age"], value, attributes)
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(mapping["power"], "2.5", {"unit_of_measurement": "kW"})
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(mapping["reply_age"], "0", {"unit_of_measurement": "s"})
    # Submit the fault and recovery back-to-back, without awaiting HA tasks.
    await hass.async_block_till_done()
    status = bridge_id(entity_registry, entry, "local_status")
    power = bridge_id(entity_registry, entry, "power")
    assert hass.states.get(status).state == "waiting_for_data"
    assert hass.states.get(power).state == "unavailable"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "energy_problem")).state
        == "on"
    )
    await republish(hass, entry, mapping, ("status",))
    assert hass.states.get(power).state == "unavailable"
    await republish(hass, entry, mapping, ("power",))
    assert hass.states.get(status).state == "receiving"
    assert hass.states.get(power).state == "2500.0"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "unavailable"
    )
    await republish(hass, entry, mapping, ("total_energy",))
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )


@pytest.mark.parametrize(
    ("key", "bad_value", "bad_attributes", "good_value", "good_attributes"),
    [
        (
            "reply_age",
            "61",
            {"unit_of_measurement": "s"},
            "0",
            {"unit_of_measurement": "s"},
        ),
        (
            "reply_age",
            "0",
            {"unit_of_measurement": "W"},
            "0",
            {"unit_of_measurement": "s"},
        ),
        (
            "reply_age",
            "0",
            {"unit_of_measurement": "s", "restored": True},
            "0",
            {"unit_of_measurement": "s"},
        ),
        ("receiver_confirmed", "on", {"restored": True}, "on", {}),
    ],
)
async def test_freshness_failure_and_recovery_while_unloaded_require_new_reports(
    hass,
    health_source,
    entity_registry,
    freezer,
    key,
    bad_value,
    bad_attributes,
    good_value,
    good_attributes,
):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(mapping[key], bad_value, bad_attributes)
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set(mapping[key], good_value, good_attributes)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    await republish(hass, entry, mapping)
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"


async def test_unchanged_health_reports_while_unloaded_do_not_invent_a_fault(
    hass, health_source, entity_registry, freezer
):
    entry = await setup_entry(hass, health_source)
    mapping = health_source[1]
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=1))
    for key in ("connection", "receiver_connection", "receiver_confirmed", "reply_age"):
        state = hass.states.get(mapping[key])
        hass.states.async_set(mapping[key], state.state, dict(state.attributes))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"
