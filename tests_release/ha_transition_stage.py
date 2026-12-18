"""One cold-process stage, run by check_ha_upgrade.py in an isolated install."""

import json
import os
from importlib.metadata import version
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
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
    import custom_components.inateck_wallbox.cloud as cloud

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


@pytest.mark.parametrize("scenario", ["local", "cloud"], indirect=True)
async def test_saved_installation_survives_package_transition(
    hass, hass_storage, saved, scenario
):
    import custom_components.inateck_wallbox as component
    import custom_components.inateck_wallbox.cloud as cloud

    manifest_path = Path(component.__file__).parent / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["version"] == os.environ["INATECK_TRANSITION_VERSION"]
    assert Path(component.__file__).resolve().is_relative_to(Path.cwd())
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
            options={"data_mode": "local_preferred", "cloud_fallback": False},
        )
        entry.add_to_hass(hass)
    for entity_id, state in source_states.items():
        attrs = {**state["attributes"], **({"restored": True} if saved else {})}
        hass.states.async_set(entity_id, state["state"], attrs)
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
        assert not hass.services.async_services().get(DOMAIN)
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
            },
            scenario,
            metadata,
        )
