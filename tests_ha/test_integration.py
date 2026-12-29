import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.source import mapping_bindings, suggested_mapping

from .flow_helpers import edit_receiver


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
    field = "binary_sensor" if key in ("connection", "energy_problem") else "sensor"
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
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "local"}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "local"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": device.id, "name": "Synthetic Charger"}
    )
    assert result["step_id"] == "entities"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], mapping)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "finish_local"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "backend": "esphome",
        "source_device_id": device.id,
        "entities": mapping,
        "entity_registry_ids": mapping_bindings(hass, mapping),
    }
    await hass.async_block_till_done()


async def test_no_local_source_still_offers_guided_local_setup(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["local", "cloud"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "local"}
    )
    assert result["step_id"] == "local_waiting"


async def test_user_menu_accepts_device_entry_collection(
    hass, source, device_registry, monkeypatch
):
    # HA's supported device collection need not expose deprecated dict methods.
    monkeypatch.setattr(device_registry, "devices", tuple(device_registry.devices))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["local", "cloud"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "local"}
    )
    assert result["step_id"] == "local"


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
    assert result["errors"] == {
        "status": "mapping_duplicate",
        "power": "mapping_duplicate",
    }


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
    assert hass.states.get(power).state == "unavailable"
    hass.states.async_set(mapping["power"], "1.5", {"unit_of_measurement": "kW"})
    await entry.runtime_data.source.async_refresh()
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
    assert output["entry_state"] == "loaded" and output["runtime_available"] is True
    assert output["available_fields"] == sorted(
        (*mapping, "active_source", "local_status")
    )
    for private in [device.id, entry.entry_id, entry.title, *mapping.values()]:
        assert private not in encoded
    assert "1500" not in encoded and "394.7" not in encoded


@pytest.mark.parametrize("lifecycle", ["failed_setup", "unloaded", "invalid_adapter"])
async def test_diagnostics_without_runtime(hass, source, lifecycle):
    if lifecycle == "unloaded":
        entry = await setup_entry(hass, source)
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        expected_state = ConfigEntryState.NOT_LOADED
    else:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Synthetic private charger title",
            data={
                "backend": (
                    "esphome"
                    if lifecycle == "failed_setup"
                    else "synthetic-private-adapter"
                ),
                "source_device_id": "synthetic-missing-private-device",
                "entities": {
                    "status": "sensor.private_missing_status",
                    "power": "sensor.private_missing_power",
                },
                "origin": {"session": "synthetic-private-session"},
            },
        )
        entry.add_to_hass(hass)
        assert not await hass.config_entries.async_setup(entry.entry_id)
        expected_state = ConfigEntryState.SETUP_ERROR
    assert entry.state is expected_state
    if lifecycle == "invalid_adapter":
        # A partial object left by failed setup is not usable runtime evidence.
        entry.runtime_data = object()
    data_before, options_before = dict(entry.data), dict(entry.options)
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert report["schema_version"] == 9
    assert report["entry_state"] == expected_state.value
    assert report["runtime_available"] is False
    assert report["adapter"] == (
        "unsupported" if lifecycle == "invalid_adapter" else "esphome"
    )
    assert report["read_only"] is True
    # Missing runtime evidence is omitted, never presented as zero activity.
    assert (
        not {"active_source", "cloud", "local_control", "available_fields"}
        & report.keys()
    )
    encoded = json.dumps(report)
    for private in (
        entry.entry_id,
        entry.title,
        source[0].id,
        *source[1].values(),
        "synthetic-private-adapter",
        "synthetic-missing-private-device",
        "sensor.private_missing_status",
        "sensor.private_missing_power",
        "synthetic-private-session",
    ):
        assert private not in encoded
    assert dict(entry.data) == data_before and dict(entry.options) == options_before
    assert entry.state is expected_state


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


@pytest.mark.parametrize("transition", ["unload", "reload"])
async def test_pending_option_update_stays_with_its_runtime(
    hass, source, entity_registry, monkeypatch, transition
):
    entry = await setup_entry(hass, source)
    runtime = entry.runtime_data
    listener = entry.update_listeners[-1]
    power = bridge_id(entity_registry, entry, "power")
    entered, release = asyncio.Event(), asyncio.Event()
    refresh = runtime.source.async_refresh

    async def delayed_refresh(*, force=False):
        entered.set()
        await release.wait()
        await refresh(force=force)

    monkeypatch.setattr(runtime.source, "async_refresh", delayed_refresh)
    pending = asyncio.create_task(listener(hass, entry))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        if transition == "reload":
            assert await asyncio.wait_for(
                hass.config_entries.async_reload(entry.entry_id), 5
            )
            await hass.async_block_till_done()
            assert entry.state is ConfigEntryState.LOADED
            assert entry.runtime_data is not runtime
            current_source = AsyncMock(wraps=entry.runtime_data.source.async_refresh)
            current_control = AsyncMock(wraps=entry.runtime_data.control.async_refresh)
            monkeypatch.setattr(
                entry.runtime_data.source, "async_refresh", current_source
            )
            monkeypatch.setattr(
                entry.runtime_data.control, "async_refresh", current_control
            )
        else:
            assert await asyncio.wait_for(
                hass.config_entries.async_unload(entry.entry_id), 5
            )
            assert entry.state is ConfigEntryState.NOT_LOADED
        release.set()
        await asyncio.wait_for(pending, 5)
        # A previously queued callback may also begin after the transition.
        await listener(hass, entry)
        if transition == "reload":
            current_source.assert_not_awaited()
            current_control.assert_not_awaited()
        hass.states.async_set(source[1]["power"], "2.5", {"unit_of_measurement": "kW"})
        await hass.async_block_till_done()
        assert bridge_id(entity_registry, entry, "power") == power
        if transition == "reload":
            assert float(hass.states.get(power).state) == 2500
        else:
            assert hass.states.get(power).state == "unavailable"
            assert hass.states.get(power).attributes["restored"]
    finally:
        release.set()
        await asyncio.gather(pending, return_exceptions=True)


@pytest.mark.parametrize("transition", ["unload", "reload"])
async def test_pending_shutdown_stops_only_its_original_runtime(
    hass, source, entity_registry, monkeypatch, transition
):
    listeners = []
    bus_type = type(hass.bus)
    listen_once = bus_type.async_listen_once

    def record_listener(bus, event_type, listener, *args, **kwargs):
        if (
            event_type == EVENT_HOMEASSISTANT_STOP
            and listener.__module__ == f"custom_components.{DOMAIN}"
        ):
            listeners.append(listener)
        return listen_once(bus, event_type, listener, *args, **kwargs)

    with monkeypatch.context() as capture:
        capture.setattr(bus_type, "async_listen_once", record_listener)
        entry = await setup_entry(hass, source)
    assert len(listeners) == 1
    shutdown = listeners[0]
    runtime = entry.runtime_data
    power = bridge_id(entity_registry, entry, "power")
    entered, release = asyncio.Event(), asyncio.Event()
    stop = runtime.control.async_stop
    calls = 0

    async def delayed_stop():
        nonlocal calls
        calls += 1
        first = calls == 1
        await stop()
        if first:
            entered.set()
            await release.wait()

    monkeypatch.setattr(runtime.control, "async_stop", delayed_stop)
    pending = asyncio.create_task(shutdown(Event(EVENT_HOMEASSISTANT_STOP)))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        if transition == "reload":
            assert await asyncio.wait_for(
                hass.config_entries.async_reload(entry.entry_id), 5
            )
            await hass.async_block_till_done()
            assert entry.state is ConfigEntryState.LOADED
            assert entry.runtime_data is not runtime
            current_stop = AsyncMock(wraps=entry.runtime_data.source.async_stop)
            monkeypatch.setattr(entry.runtime_data.source, "async_stop", current_stop)
        else:
            assert await asyncio.wait_for(
                hass.config_entries.async_unload(entry.entry_id), 5
            )
            assert entry.state is ConfigEntryState.NOT_LOADED
        release.set()
        await asyncio.wait_for(pending, 5)
        await shutdown(Event(EVENT_HOMEASSISTANT_STOP))
        assert runtime.source._closed
        if transition == "reload":
            current_stop.assert_not_awaited()
            assert not entry.runtime_data.source._closed
            hass.states.async_set(
                source[1]["power"], "2.5", {"unit_of_measurement": "kW"}
            )
            await hass.async_block_till_done()
            assert bridge_id(entity_registry, entry, "power") == power
            assert float(hass.states.get(power).state) == 2500
    finally:
        release.set()
        await asyncio.gather(pending, return_exceptions=True)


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
    result = await edit_receiver(hass, result)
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
                and not e.unique_id.startswith(entry.entry_id + "_cloud_")
            ]
        )
        == 4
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
    assert set(hass.services.async_services()[DOMAIN]) == {"export_journal"}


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
    result = await edit_receiver(hass, result)
    updated = {key: value for key, value in mapping.items() if key != "total_energy"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], updated)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert "total_energy" not in entry.data["entities"]
    assert entity_registry.async_get(derived_total) is None
    assert entity_registry.async_get(source_total) is not None
    assert hass.states.get(source_total).state == "1.234"


async def test_energy_warning_remains_visible_without_ble(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    problem = bridge_id(entity_registry, entry, "energy_problem")
    status = bridge_id(entity_registry, entry, "energy_status")
    total = bridge_id(entity_registry, entry, "total_energy")
    assert hass.states.get(problem).state == "on"
    assert hass.states.get(problem).attributes["device_class"] == "problem"
    assert hass.states.get(status).state == "Synthetic recorded energy warning"
    # A reported energy error is not hidden by a BLE disconnection; current
    # numeric readings still follow their original availability policy.
    hass.states.async_set(mapping["connection"], "off")
    await hass.async_block_till_done()
    assert hass.states.get(problem).state == "on"
    assert hass.states.get(status).state == "Synthetic recorded energy warning"
    assert hass.states.get(total).state == "unavailable"
    hass.states.async_set(mapping["energy_status"], "Synthetic hold: no invented tail")
    await hass.async_block_till_done()
    assert hass.states.get(status).state == "Synthetic hold: no invented tail"
    output = await async_get_config_entry_diagnostics(hass, entry)
    assert output["energy_quality"] == "reported_problem"
    assert "Synthetic" not in json.dumps(output)


@pytest.mark.parametrize(
    "value", ["unknown", "unavailable", "invalid", "false", "", "0"]
)
@pytest.mark.parametrize("key", ["connection", "energy_problem"])
async def test_invalid_binary_values_are_unknown_not_healthy(
    hass, source, entity_registry, key, value
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    hass.states.async_set(mapping[key], value)
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, key)).state == "unavailable"
    )
    if key == "energy_problem":
        output = await async_get_config_entry_diagnostics(hass, entry)
        assert output["energy_quality"] == "unknown"


@pytest.mark.parametrize(
    "key", ["connection", "energy_problem", "energy_status", "total_energy"]
)
async def test_restored_upstream_states_are_not_treated_as_live(
    hass, source, entity_registry, key
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    old = hass.states.get(mapping[key])
    hass.states.async_set(mapping[key], old.state, {**old.attributes, "restored": True})
    await hass.async_block_till_done()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, key)).state == "unavailable"
    )
    hass.states.async_set(mapping[key], old.state, dict(old.attributes))
    await hass.async_block_till_done()
    assert hass.states.get(bridge_id(entity_registry, entry, key)).state == old.state


async def test_quality_updates_do_not_recalculate_energy(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    _, mapping = source
    total = bridge_id(entity_registry, entry, "total_energy")
    for value, expected in [("off", "no_problem_reported"), ("on", "reported_problem")]:
        hass.states.async_set(mapping["energy_problem"], value)
        await hass.async_block_till_done()
        assert hass.states.get(total).state == "1.234"
        assert hass.states.get(mapping["total_energy"]).state == "1.234"
        output = await async_get_config_entry_diagnostics(hass, entry)
        assert output["energy_quality"] == expected
        encoded = json.dumps(output)
        for registry_id in entry.data["entity_registry_ids"].values():
            assert registry_id not in encoded


async def test_old_mapping_without_quality_fields_still_loads(
    hass, source, entity_registry
):
    device, mapping = source
    previous = {k: v for k, v in mapping.items() if not k.startswith("energy_")}
    entry = await setup_entry(hass, (device, previous))
    assert entry.data["entity_registry_ids"] == mapping_bindings(hass, previous)
    assert "energy_problem" not in entry.runtime_data.source.fields
    output = await async_get_config_entry_diagnostics(hass, entry)
    assert output["energy_quality"] == "not_configured"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )


@pytest.mark.parametrize("key", ["power", "connection", "energy_problem"])
async def test_source_rename_updates_binding_and_keeps_derived_identity(
    hass, source, entity_registry, key
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    derived = bridge_id(entity_registry, entry, key)
    binding = entry.data["entity_registry_ids"][key]
    old = hass.states.get(mapping[key])
    new_id = old.domain + ".synthetic_renamed_" + key
    entity_registry.async_update_entity(mapping[key], new_entity_id=new_id)
    hass.states.async_remove(mapping[key])
    hass.states.async_set(new_id, old.state, dict(old.attributes))
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["entities"][key] == new_id
    assert entry.data["entity_registry_ids"][key] == binding
    assert bridge_id(entity_registry, entry, key) == derived
    assert hass.states.get(derived).state != "unavailable"
    if key == "power":
        hass.states.async_set(new_id, "2800", {"unit_of_measurement": "W"})
        await hass.async_block_till_done()
        assert float(hass.states.get(derived).state) == 2800


async def test_source_rename_while_unloaded_is_resolved_on_setup(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    _, mapping = source
    derived = bridge_id(entity_registry, entry, "power")
    assert await hass.config_entries.async_unload(entry.entry_id)
    old = hass.states.get(mapping["power"])
    new_id = "sensor.synthetic_unloaded_rename"
    entity_registry.async_update_entity(mapping["power"], new_entity_id=new_id)
    hass.states.async_set(new_id, old.state, dict(old.attributes))
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED  # No leaked reload listener.
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data["entities"]["power"] == new_id
    assert bridge_id(entity_registry, entry, "power") == derived
    assert float(hass.states.get(derived).state) == 1500


async def test_rapid_source_renames_keep_final_identity(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    _, mapping = source
    old = hass.states.get(mapping["power"])
    derived = bridge_id(entity_registry, entry, "power")
    entity_registry.async_update_entity(
        mapping["power"], new_entity_id="sensor.synthetic_intermediate"
    )
    entity_registry.async_update_entity(
        "sensor.synthetic_intermediate", new_entity_id="sensor.synthetic_final"
    )
    hass.states.async_set("sensor.synthetic_final", old.state, dict(old.attributes))
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["entities"]["power"] == "sensor.synthetic_final"
    assert bridge_id(entity_registry, entry, "power") == derived
    assert float(hass.states.get(derived).state) == 1500


async def test_reusing_deleted_source_name_does_not_replace_bound_sensor(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    device, mapping = source
    binding = entry.data["entity_registry_ids"]["power"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    entity_registry.async_remove(mapping["power"])
    hass.states.async_remove(mapping["power"])
    replacement = entity_registry.async_get_or_create(
        "sensor",
        "esphome",
        "fixture_different_power_sensor",
        object_id_base="synthetic_replacement_power",
        device_id=device.id,
        config_entry=hass.config_entries.async_get_entry(device.config_entry_id),
    )
    replacement = entity_registry.async_update_entity(
        replacement.entity_id, new_entity_id=mapping["power"]
    )
    assert replacement.id != binding
    hass.states.async_set(replacement.entity_id, "9000", {"unit_of_measurement": "W"})
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.data["entity_registry_ids"]["power"] == binding


async def test_live_reused_source_name_stays_unavailable(hass, source, entity_registry):
    entry = await setup_entry(hass, source)
    device, mapping = source
    derived = bridge_id(entity_registry, entry, "power")
    entity_registry.async_remove(mapping["power"])
    hass.states.async_remove(mapping["power"])
    replacement = entity_registry.async_get_or_create(
        "sensor",
        "esphome",
        "fixture_different_live_sensor",
        object_id_base="synthetic_live_replacement",
        device_id=device.id,
        config_entry=hass.config_entries.async_get_entry(device.config_entry_id),
    )
    replacement = entity_registry.async_update_entity(
        replacement.entity_id, new_entity_id=mapping["power"]
    )
    hass.states.async_set(replacement.entity_id, "9000", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert hass.states.get(derived).state == "unavailable"
    assert hass.states.get(replacement.entity_id).state == "9000"
