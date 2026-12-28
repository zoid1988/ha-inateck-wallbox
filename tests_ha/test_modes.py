"""Cloud-only setup and conservative local/cloud selection in real HA fixtures."""

from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.inateck_wallbox import policy
from custom_components.inateck_wallbox._protocol.origin import (
    OriginError,
    OriginProblem,
)
from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.origin_flow import origin_identity

from .test_cloud import cloud_dependencies as cloud_dependencies  # noqa: PLC0414 - pytest fixture re-export
from .test_cloud import linked, until
from .test_integration import bridge_id, setup_entry
from .test_origin_flow import DEVICE, TOKEN, UID, device
from .test_origin_flow import origin_client as origin_client  # noqa: PLC0414 - pytest fixture re-export


def origin_data():
    return {
        "token": TOKEN,
        "user_id": UID,
        "device_id": DEVICE,
        "auth_id": device().auth_id,
    }


async def cloud_entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Synthetic cloud charger",
        unique_id=origin_identity(device().auth_id),
        data={"backend": "origin", "origin": origin_data()},
        options={"data_mode": "cloud"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def cloud_flow(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.MENU and "cloud" in result["menu_options"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "cloud"}
    )
    assert result["step_id"] == "origin_login"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"email": "synthetic@example.test", "password": "synthetic-do-not-store"},
    )
    assert result["step_id"] == "origin_device"
    return result


async def test_cloud_only_setup_needs_no_esphome_or_shell(
    hass, entity_registry, origin_client, cloud_dependencies
):
    result = await cloud_flow(hass)
    assert "confirm_local_device" not in result["data_schema"].schema
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": DEVICE}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "backend": "origin",
        "origin": result["data"]["origin"],
        "wallbox_identity": origin_identity(device().auth_id),
    }
    assert result["options"] == {"data_mode": "cloud"}
    entry = result["result"]
    assert entry.unique_id == origin_identity(device().auth_id)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "0"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "active_source")).state
        == "cloud"
    )
    for key in ("session_energy", "total_energy", "connection"):
        domain = "binary_sensor" if key == "connection" else "sensor"
        assert (
            entity_registry.async_get_entity_id(
                domain, DOMAIN, entry.entry_id + "_" + key
            )
            is None
        )
    encoded = str(entry.data) + str(entry.options)
    assert (
        "synthetic-do-not-store" not in encoded
        and "synthetic@example.test" not in encoded
    )
    assert "network_keys" not in encoded and "synthetic-mqtt-password" not in encoded
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["adapter"] == "origin" and diagnostic["active_source"] == "cloud"
    assert TOKEN not in str(diagnostic) and DEVICE not in str(diagnostic)


async def test_same_owned_charger_cannot_be_added_twice(
    hass, origin_client, cloud_dependencies
):
    await cloud_entry(hass)
    result = await cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": DEVICE}
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "already_configured"
    )
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_cloud_setup_login_failure_creates_no_entry(
    hass, origin_client, cloud_dependencies
):
    origin_client.async_login.side_effect = OriginError(OriginProblem.INVALID_LOGIN)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "cloud"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"email": "synthetic@example.test", "password": "synthetic-do-not-store"},
    )
    assert result["errors"] == {"base": "invalid_auth"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_cloud_raw_energy_is_separate_from_primary_energy_statistics(
    hass, entity_registry, cloud_dependencies
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    raw = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, entry.entry_id + "_cloud_session_energy"
    )
    assert raw and "state_class" not in hass.states.get(raw).attributes
    assert "total_energy" not in entry.runtime_data.source.fields
    assert "session_energy" not in entry.runtime_data.source.fields


async def test_local_preferred_never_opens_cloud_while_local_is_available(
    hass, source, entity_registry, cloud_dependencies
):
    client, broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        options={
            "data_mode": "local_preferred",
            "cloud_fallback": True,
            "cloud_readings": True,
        },
    )
    await hass.async_block_till_done()
    for _ in range(3):
        await entry.runtime_data.source.async_refresh()
    client.async_profile.assert_not_awaited()
    factory.assert_not_called()
    assert broker.entered == 0 and entry.runtime_data.cloud.status == "disabled"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "active_source")).state
        == "local"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )


async def test_local_loss_without_fallback_permission_stays_offline(
    hass, source, entity_registry, cloud_dependencies
):
    client, _broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred", "cloud_fallback": False}
    )
    await hass.async_block_till_done()
    with patch.object(policy, "LOCAL_LOSS_SECONDS", 0):
        hass.states.async_set(source[1]["connection"], "off")
        await hass.async_block_till_done()
        await entry.runtime_data.source.async_refresh()
    factory.assert_not_called()
    client.async_profile.assert_not_awaited()
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "energy_problem")).state
        == "on"
    )


async def test_debounced_fallback_and_recovery_preserve_entities_and_energy(
    hass, source, entity_registry, cloud_dependencies
):
    client, broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    chosen = entry.runtime_data.source
    clock = [100.0]
    chosen._now = lambda: clock[0]
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred", "cloud_fallback": True}
    )
    await hass.async_block_till_done()
    identities = {
        k: bridge_id(entity_registry, entry, k)
        for k in (
            "power",
            "total_energy",
            "session_energy",
            "active_source",
            "energy_problem",
        )
    }
    hass.states.async_set(source[1]["connection"], "off")
    await hass.async_block_till_done()
    clock[0] = 129
    await chosen.async_refresh()
    factory.assert_not_called()
    clock[0] = 130
    await chosen.async_refresh()
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert hass.states.get(identities["active_source"]).state == "cloud"
    assert hass.states.get(identities["power"]).state == "0"
    assert hass.states.get(identities["total_energy"]).state == "unavailable"
    assert hass.states.get(identities["session_energy"]).state == "unavailable"
    assert hass.states.get(identities["energy_problem"]).state == "on"
    hass.states.async_set(source[1]["connection"], "on")
    await hass.async_block_till_done()
    # A transport reconnect cannot make cached measurements current again.
    for key in ("status", "power", "total_energy", "session_energy"):
        state = hass.states.get(source[1][key])
        hass.states.async_set(state.entity_id, state.state, dict(state.attributes))
    await chosen.async_refresh()
    clock[0] = 139
    await chosen.async_refresh()
    assert broker.closed == 0
    clock[0] = 140
    await chosen.async_refresh()
    await hass.async_block_till_done()
    assert broker.closed == 1 and entry.runtime_data.cloud._task is None
    assert hass.states.get(identities["active_source"]).state == "local"
    assert hass.states.get(identities["power"]).state == "1500.0"
    assert hass.states.get(identities["total_energy"]).state == "1.234"
    assert hass.states.get(source[1]["total_energy"]).state == "1.234"
    assert identities == {k: bridge_id(entity_registry, entry, k) for k in identities}
    assert client.async_profile.await_count == 1 and factory.call_count == 1
    assert all(t.endswith(("/receive", "/send/server")) for t, _, _ in broker.published)


async def test_switch_existing_entry_to_cloud_and_back_does_not_splice_counters(
    hass, source, entity_registry, cloud_dependencies
):
    entry = await linked(hass, source)
    original_id = entry.unique_id
    total = bridge_id(entity_registry, entry, "total_energy")
    hass.config_entries.async_update_entry(entry, options={"data_mode": "cloud"})
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert hass.states.get(total).state == "unavailable"
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "0"
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred"}
    )
    await hass.async_block_till_done()
    assert hass.states.get(total).state == "1.234" and entry.unique_id == original_id
    assert entry.runtime_data.cloud._task is None


@pytest.mark.parametrize(
    "options",
    [
        {"data_mode": "cloud", "cloud_fallback": False},
        {"data_mode": "local_preferred", "cloud_fallback": True},
    ],
)
async def test_options_require_origin_before_any_cloud_use(
    hass, source, cloud_dependencies, options
):
    entry = await setup_entry(hass, source)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "data_source"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    assert result["errors"] == {"base": "origin_required"}
    cloud_dependencies[2].assert_not_called()


async def test_cloud_only_can_attach_local_receiver_without_new_wallbox_entry(
    hass, source, entity_registry, cloud_dependencies
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    await hass.async_block_till_done()
    original_id = entry.unique_id
    power = bridge_id(entity_registry, entry, "power")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["step_id"] == "local"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"source_device_id": source[0].id}
    )
    assert result["step_id"] == "entities"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], source[1]
    )
    assert result["step_id"] == "attachment_review"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "confirm_local_attachment"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "reconfigure_successful"
    )
    await hass.async_block_till_done()
    assert (
        entry.data["backend"] == "esphome"
        and entry.options["data_mode"] == "local_preferred"
    )
    assert (
        entry.unique_id == original_id
        and bridge_id(entity_registry, entry, "power") == power
    )
    assert hass.states.get(power).state == "1500.0"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )
    assert entry.runtime_data.cloud.status == "disabled"


async def test_deleted_local_source_can_fall_back_after_reload(
    hass, source, entity_registry, cloud_dependencies
):
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred", "cloud_fallback": True}
    )
    await hass.async_block_till_done()
    entity_registry.async_remove(source[1]["power"])
    await hass.async_block_till_done()
    with patch.object(policy, "LOCAL_LOSS_SECONDS", 0):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.source.active_source == "cloud"
    assert entry.data["entities"]["power"] == source[1]["power"]


async def test_unload_during_fallback_leaves_no_reconnecting_worker(
    hass, source, cloud_dependencies
):
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={"data_mode": "cloud"})
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    selected = entry.runtime_data.source
    factory = cloud_dependencies[2]
    assert await hass.config_entries.async_unload(entry.entry_id)
    await selected.async_refresh(force=True)
    assert selected._closed and not selected._unsub and selected.cloud._task is None
    assert factory.call_count == 1


async def test_unlink_cloud_only_keeps_entry_and_removes_measurements(
    hass, entity_registry, cloud_dependencies
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "origin_remove"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    await hass.async_block_till_done()
    assert "origin" not in entry.data and entry.state is ConfigEntryState.LOADED
    assert (
        entry.runtime_data.cloud.status == "setup_required"
        and entry.runtime_data.cloud._task is None
    )
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "power")).state
        == "unavailable"
    )


async def test_cold_local_loss_also_waits_before_opening_cloud(
    hass, source, cloud_dependencies
):
    hass.states.async_set(source[1]["connection"], "off")
    entry = await linked(hass, source)
    selected = entry.runtime_data.source
    clock = [100.0]
    selected._now = lambda: clock[0]
    hass.config_entries.async_update_entry(
        entry, options={"data_mode": "local_preferred", "cloud_fallback": True}
    )
    await hass.async_block_till_done()
    cloud_dependencies[2].assert_not_called()
    clock[0] = 129
    await selected.async_refresh()
    cloud_dependencies[2].assert_not_called()
    clock[0] = 130
    await selected.async_refresh()
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    assert selected.active_source == "cloud"


async def test_cancel_cloud_setup_after_login_saves_no_session(
    hass, origin_client, cloud_dependencies
):
    result = await cloud_flow(hass)
    assert not hass.config_entries.async_entries(DOMAIN)
    hass.config_entries.flow.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    assert not hass.config_entries.async_entries(DOMAIN)
    cloud_dependencies[2].assert_not_called()


async def test_unlinked_charger_still_blocks_a_duplicate_entry(
    hass, origin_client, cloud_dependencies
):
    entry = await cloud_entry(hass)
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "origin_remove"}
    )
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    await hass.async_block_till_done()
    result = await cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": DEVICE}
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "already_configured"
    )


async def test_local_link_cannot_claim_already_configured_cloud_charger(
    hass, source, origin_client, cloud_dependencies
):
    existing = await cloud_entry(hass)
    local = await setup_entry(hass, source)
    result = await hass.config_entries.options.async_init(local.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "origin_login"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"email": "synthetic@example.test", "password": "synthetic-only"},
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"device_id": DEVICE, "confirm_local_device": True}
    )
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "already_configured"
    )
    assert "origin" not in local.data and existing.state is ConfigEntryState.LOADED
