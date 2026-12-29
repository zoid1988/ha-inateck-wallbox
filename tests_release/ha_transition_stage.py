"""One cold-process stage, run by check_ha_upgrade.py in an isolated install."""

import base64
import json
import os
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import category_registry as cr
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers import restore_state as rs
from homeassistant.helpers.storage import Store
from pytest_homeassistant.common import MockConfigEntry, flush_store, mock_storage

from custom_components.inateck_wallbox.const import DOMAIN, FIELDS

VALUES = {
    "status": ("Ladestecker nicht eingesteckt", None),
    "power": ("1.5", "kW"),
    "current": ("0", "A"),
    "current_limit": ("13", "A"),
    "voltage": ("394.7", "V"),
    "temperature": ("23", "°C"),
    "session_energy": ("30", "Wh"),
    "total_energy": ("1.234", "kWh"),
    "connection": ("on", None),
    "energy_status": ("Synthetic recorded energy warning", None),
    "energy_problem": ("on", None),
}


@pytest.fixture
def load_registries():
    return False


@pytest.fixture
def scenario(request):
    return request.param


@pytest.fixture
def saved(scenario):
    path = os.environ.get("INATECK_TRANSITION_INPUT")
    return json.loads(Path(path).read_text())[scenario] if path else None


@pytest.fixture
def hass_storage(saved):
    with mock_storage(saved["storage"] if saved else {}) as data:
        yield data


async def registries(hass):
    # Match normal boot order; registries attach shutdown cleanup before running.
    hass.set_state(CoreState.not_running)
    dr.async_setup(hass)
    for module in (ar, cr, dr, er, fr, ir, lr, rs):
        await module.async_load(hass)
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()


def derived(registry, entry):
    return {
        item.unique_id.removeprefix(entry.entry_id + "_"): {
            "id": item.id,
            "entity_id": item.entity_id,
            "unique_id": item.unique_id,
            "device_id": item.device_id,
            "name": item.name,
            "disabled_by": item.disabled_by,
        }
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
    }


async def save_snapshot(
    hass,
    registry,
    storage,
    entry,
    source_states,
    expected,
    checks,
    scenario,
    metadata=None,
):
    hass.config_entries._async_schedule_save()
    for store in (
        hass.config_entries._store,
        dr.async_get(hass)._store,
        registry._store,
    ):
        await flush_store(store)
    output = Path(os.environ["INATECK_TRANSITION_OUTPUT"])
    data = json.loads(output.read_text()) if output.exists() else {}
    data[scenario] = {
        "storage": storage,
        "entry_id": entry.entry_id,
        "entry_data": dict(entry.data),
        "source_states": source_states,
        "expected": expected,
        "measurement_metadata": metadata,
        "checks": {
            **checks,
            "homeassistant_version": version("homeassistant"),
            "preserved_entity_count": len(expected),
        },
    }
    output.write_text(json.dumps(data))


async def cloud_transition(hass, storage, saved, scenario):
    from custom_components.inateck_wallbox import cloud

    if saved:
        await hass.config_entries.async_initialize()
    await registries(hass)
    registry = er.async_get(hass)
    if saved:
        entry = hass.config_entries.async_get_entry(saved["entry_id"])
    else:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Synthetic cloud package transition",
            unique_id="synthetic-cloud-transition",
            data={
                "backend": "origin",
                "origin": {
                    "token": "synthetic-transition-session",
                    "user_id": "synthetic-user",
                    "device_id": "synthetic-device",
                    "auth_id": "synthetic-auth",
                },
            },
            options={"data_mode": "cloud"},
        )
        entry.add_to_hass(hass)
    with (
        patch.object(cloud, "async_cached_secret", AsyncMock(return_value=None)),
        patch.object(cloud, "make_origin_client") as account,
        patch.object(cloud, "mqtt_client") as broker,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        fields = derived(registry, entry)
        if not saved:
            registry.async_update_entity(
                fields["power"]["entity_id"],
                new_entity_id="sensor.synthetic_cloud_custom_power",
                name="Synthetic cloud name",
            )
            await hass.async_block_till_done()
            fields = derived(registry, entry)
        expected = saved["expected"] if saved else fields
        if saved:
            assert entry.data == saved["entry_data"]
            for key, value in expected.items():
                assert fields[key] == value, key
        assert entry.options == {"data_mode": "cloud"}
        assert entry.data["origin"]["token"] == "synthetic-transition-session"
        assert hass.states.get(fields["power"]["entity_id"]).state == "unavailable"
        assert "total_energy" not in fields and "session_energy" not in fields
        raw = hass.states.get(fields["cloud_session_energy"]["entity_id"])
        assert "state_class" not in raw.attributes
        assert entry.runtime_data.cloud.status == "setup_required"
        account.assert_not_called()
        broker.assert_not_called()
        await save_snapshot(
            hass,
            registry,
            storage,
            entry,
            {},
            expected,
            {
                "registry_identity_preserved": True,
                "customization_preserved": True,
                "origin_link_preserved": True,
                "offline_values_unavailable": True,
                "no_energy_totals_created": True,
                "no_receiver_required": True,
            },
            scenario,
        )


async def retained_transition(hass, storage, saved, scenario):
    from custom_components.inateck_wallbox import cloud
    from custom_components.inateck_wallbox.const import CONF_RETAINED_FIELDS

    if saved:
        await hass.config_entries.async_initialize()
    await registries(hass)
    registry = er.async_get(hass)
    retained = [
        "session_energy",
        "total_energy",
        "connection",
        "energy_problem",
        "local_status",
    ]
    if saved:
        entry = hass.config_entries.async_get_entry(saved["entry_id"])
    else:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Synthetic retained-local transition",
            unique_id="synthetic-retained-transition",
            data={
                "backend": "origin",
                "origin": {"token": "synthetic-transition-session"},
                CONF_RETAINED_FIELDS: retained,
            },
            options={
                "data_mode": "cloud",
                "cloud_fallback": False,
                "cloud_readings": False,
            },
        )
        entry.add_to_hass(hass)
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, entry.entry_id)},
            name="Synthetic retained-local device",
        )
        for key in retained:
            retained_entity = registry.async_get_or_create(
                "binary_sensor"
                if key in ("connection", "energy_problem")
                else "sensor",
                DOMAIN,
                entry.entry_id + "_" + key,
                object_id_base="synthetic_retained_" + key,
                device_id=device.id,
                config_entry=entry,
            )
            registry.async_update_entity(
                retained_entity.entity_id, name="Retained custom " + key
            )
    # A cached number is not a new local measurement after an actual process restart.
    for key, value in derived(registry, entry).items():
        if key in retained:
            hass.states.async_set(value["entity_id"], "999", {"restored": True})
    with (
        patch.object(cloud, "async_cached_secret", AsyncMock(return_value=None)),
        patch.object(cloud, "make_origin_client") as account,
        patch.object(cloud, "mqtt_client") as broker,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        fields = derived(registry, entry)
        expected = saved["expected"] if saved else fields
        assert fields == expected
        assert entry.runtime_data.source.local is None
        assert entry.data[CONF_RETAINED_FIELDS] == retained
        for key in retained:
            assert hass.states.get(fields[key]["entity_id"]).state == "unavailable"
            assert fields[key]["name"] == "Retained custom " + key
        account.assert_not_called()
        broker.assert_not_called()
        await save_snapshot(
            hass,
            registry,
            storage,
            entry,
            {},
            expected,
            {
                "retained_registry_identity_preserved": True,
                "customization_preserved": True,
                "cached_local_values_unavailable": True,
                "no_local_source": True,
                "account_not_requested": True,
                "no_control_advertised": entry.runtime_data.control is None,
            },
            scenario,
        )


async def journal_transition(hass, storage, saved, scenario):
    from custom_components.inateck_wallbox import cloud
    from custom_components.inateck_wallbox.journal import KEY_PREFIX
    from custom_components.inateck_wallbox.journal_model import Journal

    if saved:
        await hass.config_entries.async_initialize()
    await registries(hass)
    registry = er.async_get(hass)
    if saved:
        entry = hass.config_entries.async_get_entry(saved["entry_id"])
    else:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Synthetic saved journal",
            data={"backend": "origin", "origin": {"token": "synthetic-only"}},
            options={"data_mode": "cloud"},
        )
        entry.add_to_hass(hass)
        book = Journal("Europe/Vienna", "EUR")
        now = datetime(2026, 12, 29, 12, tzinfo=UTC)
        book.configure({"enabled": True, "use_energy": True, "idle_minutes": 1}, now)
        book.add_tariff("2026-12-29", "0.30", now)
        for seconds, power, counter in [
            (0, 0, "1"),
            (30, 2000, "1.01"),
            (60, 2000, "1.03"),
            (90, 0, "1.04"),
            (120, 0, "1.04"),
            (150, 0, "1.04"),
            (180, 2000, "1.05"),
        ]:
            book.observe(
                now + timedelta(seconds=seconds),
                power,
                counter,
                source="local",
                epoch="synthetic",
                energy_ok=True,
            )
        await Store(hass, 1, KEY_PREFIX + entry.entry_id).async_save(book.dump())
    with (
        patch.object(cloud, "async_cached_secret", AsyncMock(return_value=None)),
        patch.object(cloud, "make_origin_client") as account,
        patch.object(cloud, "mqtt_client") as broker,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        journal = entry.runtime_data.journal
        assert len(journal.book.records) == 2 and journal.book.current is None
        complete, interrupted = journal.book.records
        assert journal.book.public_row(complete)["energy_kwh"] == "0.04"
        assert journal.book.public_row(complete)["cost"] == "0.0120"
        assert journal.book.public_row(interrupted)["energy_kwh"] is None
        assert interrupted["finish_reason"] == "restart"
        fields = derived(registry, entry)
        if not saved:
            registry.async_update_entity(
                fields["journal"]["entity_id"], name="Synthetic journal name"
            )
            await hass.async_block_till_done()
            fields = derived(registry, entry)
        else:
            assert fields == saved["expected"]
        await journal.async_save()
        account.assert_not_called()
        broker.assert_not_called()
        await save_snapshot(
            hass,
            registry,
            storage,
            entry,
            {},
            saved["expected"] if saved else fields,
            {
                "journal_history_preserved": True,
                "exact_energy_and_cost": True,
                "interrupted_session_unknown": True,
                "customization_preserved": True,
                "account_not_requested": True,
            },
            scenario,
        )


SCENARIOS = ["local", "cloud", "local_control"]
if os.environ.get("INATECK_RETAINED_CHECK") == "1":
    SCENARIOS.append("retained_local")
if os.environ.get("INATECK_JOURNAL_CHECK") == "1":
    SCENARIOS.append("journal")


@pytest.mark.parametrize("scenario", SCENARIOS, indirect=True)
async def test_saved_installation_survives_package_transition(
    hass, hass_storage, saved, scenario
):
    import custom_components.inateck_wallbox as component
    from custom_components.inateck_wallbox import cloud

    manifest_path = Path(component.__file__).parent / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["version"] == os.environ["INATECK_TRANSITION_VERSION"]
    assert Path(component.__file__).resolve().is_relative_to(Path.cwd())
    if scenario == "journal":
        await journal_transition(hass, hass_storage, saved, scenario)
        return
    if scenario == "retained_local":
        await retained_transition(hass, hass_storage, saved, scenario)
        return
    if scenario == "cloud":
        await cloud_transition(hass, hass_storage, saved, scenario)
        return
    if saved:
        await hass.config_entries.async_initialize()
    else:
        parent = MockConfigEntry(domain="esphome", title="Synthetic ESP")
        parent.add_to_hass(hass)
    await registries(hass)
    registry = er.async_get(hass)
    if saved:
        entry = hass.config_entries.async_get_entry(saved["entry_id"])
        mapping = entry.data["entities"]
        source_states = saved["source_states"]
    else:
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=parent.entry_id,
            identifiers={("esphome", "synthetic-package-transition")},
            name="Synthetic ESP",
        )
        mapping, source_states = {}, {}
        for field in FIELDS:
            if field.key not in VALUES:
                continue
            item = registry.async_get_or_create(
                field.domain,
                "esphome",
                "transition_" + field.key,
                object_id_base="synthetic_transition_" + field.key,
                device_id=device.id,
                config_entry=parent,
                original_name=field.original_name,
            )
            mapping[field.key] = item.entity_id
            value, unit = VALUES[field.key]
            source_states[item.entity_id] = {
                "state": value,
                "attributes": {"unit_of_measurement": unit} if unit else {},
            }
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Synthetic package transition",
            unique_id="esphome_" + device.id,
            data={
                "backend": "esphome",
                "source_device_id": device.id,
                "entities": mapping,
                "receiver_binding": {
                    "source_device": device.id,
                    "wallbox_mac": "000000000001",
                    "schema": 1,
                },
                "origin": {
                    "token": "synthetic-transition-session",
                    "user_id": "synthetic-user",
                    "device_id": "synthetic-device",
                    "auth_id": "synthetic-auth",
                },
            },
            options={
                "data_mode": "local_preferred",
                "cloud_fallback": False,
                **(
                    {"local_control_enabled": True}
                    if scenario == "local_control"
                    else {}
                ),
            },
        )
        entry.add_to_hass(hass)
    for entity_id, state in source_states.items():
        attrs = {**state["attributes"], **({"restored": True} if saved else {})}
        hass.states.async_set(entity_id, state["state"], attrs)
    native_client = None
    native_parent = None
    if scenario == "local_control":
        # Advertise a compatible synthetic endpoint even to the old archive.
        # Nothing can execute: a release-locked candidate must not call it.
        from aioesphomeapi import UserService, UserServiceArg, UserServiceArgType
        from aioesphomeapi.model import SupportsResponseType

        device = dr.async_get(hass).async_get(entry.data["source_device_id"])
        native_parent = hass.config_entries.async_get_entry(device.config_entry_id)
        native_client = SimpleNamespace(
            noise_psk=base64.b64encode(bytes(range(32))).decode(),
            execute_service=AsyncMock(
                side_effect=AssertionError("Unexpected control RPC")
            ),
        )
        service = UserService(
            name="inateck_receiver_control_v1",
            key=77,
            supports_response=SupportsResponseType.ONLY,
            args=[
                UserServiceArg(
                    name=name,
                    type=(
                        UserServiceArgType.INT
                        if name == "amps"
                        else UserServiceArgType.STRING
                    ),
                )
                for name in (
                    "operation",
                    "request_id",
                    "target_mac",
                    "expected_boot",
                    "action",
                    "amps",
                )
            ],
        )
        native_parent.runtime_data = SimpleNamespace(
            available=True,
            main_device_entry_id=device.id,
            client=native_client,
            services={77: service},
        )
        native_parent._async_set_state(hass, ConfigEntryState.LOADED, None)
    with (
        patch.object(cloud, "make_origin_client") as account,
        patch.object(cloud, "mqtt_client") as broker,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        fields = derived(registry, entry)
        if saved:
            assert hass.states.get(fields["power"]["entity_id"]).state == "unavailable"
            # Keep the real 10 s recovery policy; advance its monotonic test clock.
            clock = [100.0]
            entry.runtime_data.source._now = lambda: clock[0]
            for keys in (
                ("connection",),
                tuple(k for k in mapping if k != "connection"),
            ):
                for key in keys:
                    state = source_states[mapping[key]]
                    hass.states.async_set(
                        mapping[key], state["state"], state["attributes"]
                    )
                await entry.runtime_data.source.async_refresh()
                await hass.async_block_till_done()
            clock[0] = 109.9
            await entry.runtime_data.source.async_refresh()
            assert hass.states.get(fields["power"]["entity_id"]).state == "unavailable"
            clock[0] = 110.0
            await entry.runtime_data.source.async_refresh()
            await hass.async_block_till_done()
        else:
            registry.async_update_entity(
                fields["power"]["entity_id"],
                new_entity_id="sensor.synthetic_custom_power",
                name="Synthetic custom name",
            )
            registry.async_update_entity(
                fields["temperature"]["entity_id"],
                disabled_by=er.RegistryEntryDisabler.USER,
            )
            await hass.async_block_till_done()
            fields = derived(registry, entry)
        assert hass.states.get(fields["power"]["entity_id"]).state == "1500.0"
        assert hass.states.get(fields["total_energy"]["entity_id"]).state == "1.234"
        assert hass.states.get(fields["session_energy"]["entity_id"]).state == "0.03"
        assert hass.states.get(fields["energy_problem"]["entity_id"]).state == "on"
        assert entry.options == {
            "data_mode": "local_preferred",
            "cloud_fallback": False,
            **({"local_control_enabled": True} if scenario == "local_control" else {}),
        }
        assert entry.data["origin"]["token"] == "synthetic-transition-session"
        assert entry.data["receiver_binding"] == {
            "source_device": entry.data["source_device_id"],
            "wallbox_mac": "000000000001",
            "schema": 1,
        }
        expected = saved["expected"] if saved else fields
        metadata = {
            key: {
                attribute: hass.states.get(fields[key]["entity_id"]).attributes.get(
                    attribute
                )
                for attribute in ("unit_of_measurement", "device_class", "state_class")
            }
            for key in ("power", "session_energy", "total_energy")
        }
        if saved:
            for key, value in expected.items():
                assert fields[key] == value, key
            assert entry.data == saved["entry_data"]
            assert metadata == saved["measurement_metadata"]
        account.assert_not_called()
        broker.assert_not_called()
        assert set(hass.services.async_services().get(DOMAIN, {})) <= {"export_journal"}
        control_check = "not_advertised"
        if native_client is not None:
            control = getattr(entry.runtime_data, "control", None)
            if control is None:
                assert not any(key.startswith("control_") for key in fields)
                control_check = "adapter_absent"
            else:
                assert control.supported and not control.available
                assert control.diagnostic_summary()["release_locked"]
                if "owner_enabled" in control.diagnostic_summary():
                    assert control.diagnostic_summary()["owner_enabled"] is True
                assert all(
                    "control_" + key in fields
                    for key in ("start", "stop", "current", "status")
                )
                for key in ("start", "stop", "current"):
                    # Preserve a saved user enable; defaults are disabled.
                    if not saved or "control_" + key not in saved["expected"]:
                        assert fields["control_" + key]["disabled_by"] is not None
                from custom_components.inateck_wallbox.control import ControlError

                with pytest.raises(ControlError, match="locked"):
                    await control.execute("start")
                if not saved:
                    registry.async_update_entity(
                        fields["control_start"]["entity_id"], disabled_by=None
                    )
                    await hass.async_block_till_done()
                    fields = derived(registry, entry)
                    assert (
                        hass.states.get(fields["control_start"]["entity_id"]).state
                        == "unavailable"
                    )
                    expected = fields
                native_client.execute_service.assert_not_called()
                control_check = "release_locked_no_rpc"
        await save_snapshot(
            hass,
            registry,
            hass_storage,
            entry,
            source_states,
            expected,
            {
                "registry_identity_preserved": True,
                "energy_values_preserved": True,
                "measurement_metadata_preserved": True,
                "customization_preserved": True,
                "cloud_not_opened": True,
                "receiver_binding_preserved": True,
                "restored_values_rejected": bool(saved),
                "control_adapter": control_check,
            },
            scenario,
            metadata,
        )
    if native_parent is not None:
        native_parent._async_set_state(hass, ConfigEntryState.NOT_LOADED, None)
