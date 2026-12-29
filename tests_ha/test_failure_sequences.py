"""Whole failure/recovery sequences with synthetic HA, MQTT and Origin only."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiomqtt
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import issue_registry as ir

from custom_components.inateck_wallbox import cloud as module
from custom_components.inateck_wallbox._protocol.codec import (
    decode_packet,
    encode_packet,
)
from custom_components.inateck_wallbox._protocol.origin import (
    OriginError,
    OriginProblem,
)
from custom_components.inateck_wallbox.const import DOMAIN
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.source_issue import source_issue_id

from .test_cloud import Broker, linked, until
from .test_cloud import cloud_dependencies as cloud_dependencies  # noqa: PLC0414 - fixture re-export
from .test_integration import bridge_id, setup_entry
from .test_modes import cloud_entry
from .test_origin_flow import TOKEN, device


def latest_request(broker):
    return next(
        decode_packet(payload, device().network_keys)
        for topic, payload, _ in reversed(broker.published)
        if topic.endswith("/receive")
    )


def measurement_reply(request, voltage=2410):
    measurement = (
        b"\x00"
        + (100).to_bytes(3, "big")
        + b"\0\0"
        + voltage.to_bytes(2, "big")
        + b"\0\0"
        + (10).to_bytes(4, "big")
    )
    return encode_packet(
        0x53,
        b"\0\xc3\0\0\xc3\x02\x0e" + measurement,
        sequence=request.sequence,
        nonce=123,
        keys=device().network_keys,
    )


async def deliver(broker, payload, *, retained=False):
    await broker.queue.put(
        SimpleNamespace(topic=device().receive_topic, payload=payload, retain=retained)
    )


async def test_live_cloud_disconnect_rejects_old_data_until_new_correlated_reply(
    hass, entity_registry, cloud_dependencies
):
    _client, first, factory = cloud_dependencies
    second = Broker()
    second.respond = False
    factory.side_effect = [first, second]
    with patch.object(module, "RETRY_DELAYS", (0, 0, 0)):
        entry = await cloud_entry(hass)
        cloud = entry.runtime_data.cloud
        await until(lambda: cloud.state.accepted == 1)
        await hass.async_block_till_done()
        power = bridge_id(entity_registry, entry, "power")
        active = bridge_id(entity_registry, entry, "active_source")
        assert hass.states.get(active).state == "cloud"
        assert hass.states.get(power).state == "0"
        stale_frame = measurement_reply(latest_request(first))

        await first.queue.put(aiomqtt.MqttError("synthetic-network-drop"))
        await until(lambda: any(t.endswith("/receive") for t, _, _ in second.published))
        await hass.async_block_till_done()
        assert first.closed == 1 and second.entered == 1
        assert cloud.broker_connected and not cloud.value("fresh")
        assert hass.states.get(active).state == "none"
        assert hass.states.get(power).state == "unavailable"

        rejected = cloud.state.rejected
        await deliver(second, stale_frame)
        await deliver(second, measurement_reply(latest_request(second)), retained=True)
        await until(lambda: cloud.state.rejected == rejected + 2)
        assert not cloud.value("fresh") and not cloud.available("power")

        await deliver(second, measurement_reply(latest_request(second)))
        await until(lambda: cloud.state.accepted == 2)
        await hass.async_block_till_done()
        assert hass.states.get(active).state == "cloud"
        assert hass.states.get(power).state == "0"
        assert cloud.value("voltage") == 241
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert second.closed == 1
        assert not cloud._listeners and cloud._task is None and cloud._timer is None


async def test_auth_expires_after_cloud_was_live_without_breaking_local_data(
    hass, source, entity_registry, cloud_dependencies
):
    client, broker, factory = cloud_dependencies
    client.async_profile.side_effect = [
        client.async_profile.return_value,
        OriginError(OriginProblem.AUTH_REQUIRED),
    ]
    entry = await linked(hass, source)
    with patch.object(module, "RETRY_DELAYS", (0, 0, 0)):
        hass.config_entries.async_update_entry(
            entry, options={module.CLOUD_ENABLED: True}
        )
        cloud = entry.runtime_data.cloud
        await until(lambda: cloud.state.accepted == 1)
        await broker.queue.put(aiomqtt.MqttError("synthetic-network-drop"))
        await until(lambda: cloud.status == "reauth_required")
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert broker.closed == 1 and factory.call_count == 1
        assert not cloud.available("power") and not cloud.value("fresh")
        assert cloud._task.done() and cloud._timer is None
        for _ in range(3):
            await entry.runtime_data.source.async_refresh()
        assert client.async_profile.await_count == 2
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "power")).state
            == "1500.0"
        )
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
            == "1.234"
        )
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "energy_problem")).state
            == "on"
        )
        reauth = [
            f
            for f in hass.config_entries.flow.async_progress()
            if f["context"].get("source") == "reauth"
        ]
        assert len(reauth) == 1
        report = await async_get_config_entry_diagnostics(hass, entry)
        assert report["cloud"]["status"] == "reauth_required"
        assert TOKEN not in str(report) and device().auth_id not in str(report)


async def test_disable_while_origin_request_is_pending_cancels_without_mqtt(
    hass, source, entity_registry, cloud_dependencies
):
    client, _broker, factory = cloud_dependencies
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def stalled_profile(*args):
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    client.async_profile.side_effect = stalled_profile
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await until(started.is_set)
    cloud = entry.runtime_data.cloud
    task = cloud._task
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: False})
    await until(cancelled.is_set)
    await hass.async_block_till_done()
    assert task.done() and task.cancelled()
    assert cloud.status == "disabled" and cloud._task is None and cloud._timer is None
    factory.assert_not_called()
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )


async def test_repeated_reload_closes_old_cloud_workers_and_retains_entity_ids(
    hass, entity_registry, cloud_dependencies
):
    client, _unused, factory = cloud_dependencies
    brokers = []

    def new_broker(*args):
        broker = Broker()
        brokers.append(broker)
        return broker

    factory.side_effect = new_broker
    entry = await cloud_entry(hass)
    power = bridge_id(entity_registry, entry, "power")
    for _ in range(6):
        old = entry.runtime_data
        await until(lambda old=old: old.cloud.state.accepted == 1)
        await hass.async_block_till_done()
        task = old.cloud._task
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert old.source._closed and old.cloud._closed
        assert task.done() and old.cloud._task is None and old.cloud._timer is None
        assert not old.source._listeners and not old.source._unsub
        assert not old.cloud._listeners
        assert old.source._task is None or old.source._task.done()
        assert all(b.entered == b.closed == 1 for b in brokers)
        calls = factory.call_count
        await old.source.async_refresh(force=True)
        await old.cloud.async_apply(enabled=True, force=True)
        assert factory.call_count == calls
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert bridge_id(entity_registry, entry, "power") == power
    await until(lambda: entry.runtime_data.cloud.state.accepted == 1)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert len(brokers) == 7 and all(b.entered == b.closed == 1 for b in brokers)
    assert client.async_profile.await_count == 7
    assert all(latest_request(b).command == 0x52 for b in brokers)
    assert set(hass.services.async_services().get("inateck_wallbox", {})) <= {
        "export_journal"
    }


@pytest.mark.parametrize("mode", ["local", "cloud"])
async def test_removal_after_failed_unload_closes_owned_resources(
    hass, source, entity_registry, cloud_dependencies, mode
):
    _client, broker, factory = cloud_dependencies
    entry = (
        await cloud_entry(hass) if mode == "cloud" else await setup_entry(hass, source)
    )
    runtime = entry.runtime_data
    if mode == "cloud":
        await until(lambda: runtime.cloud.state.accepted == 1)
    await hass.async_block_till_done()
    worker = runtime.cloud._task
    try:
        with patch.object(
            hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
        ):
            assert not await hass.config_entries.async_unload(entry.entry_id)
        assert entry.state is ConfigEntryState.FAILED_UNLOAD
        assert entry.runtime_data is runtime
        assert not runtime.source._closed
        result = await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert result["require_restart"] is True
        assert hass.config_entries.async_get_entry(entry.entry_id) is None
        assert runtime.source._closed and runtime.cloud._closed
        assert not runtime.source._unsub
        assert runtime.source._task is None or runtime.source._task.done()
        assert runtime.cloud._task is None and runtime.cloud._timer is None
        assert not entry.update_listeners
        assert runtime.unsubscribe is not None
        runtime.unsubscribe()  # Repeated cleanup must remain harmless.
        if runtime.control:
            assert runtime.control.diagnostic_summary()["stopped"]
            assert not runtime.control.diagnostic_summary()["monitoring"]
        if mode == "cloud":
            assert worker.done() and broker.entered == broker.closed == 1
        else:
            factory.assert_not_called()
            assert all(
                entity_registry.async_get(entity_id) for entity_id in source[1].values()
            )
            entity_registry.async_remove(source[1]["power"])
            await hass.async_block_till_done()
            assert (
                ir.async_get(hass).async_get_issue(
                    DOMAIN, source_issue_id(entry.entry_id)
                )
                is None
            )
        attempts = factory.call_count
        await runtime.source.async_refresh(force=True)
        await runtime.cloud.async_apply(enabled=True, force=True)
        assert factory.call_count == attempts
    finally:
        if runtime.control:
            await runtime.control.async_stop()
        await runtime.source.async_stop()


async def test_live_cloud_failure_exhausts_retries_and_explicit_retry_recovers(
    hass, entity_registry, cloud_dependencies
):
    client, broker, factory = cloud_dependencies
    error = aiomqtt.MqttError("synthetic-secret-never-log")
    factory.side_effect = [broker, error, error, error]
    with patch.object(module, "RETRY_DELAYS", (0, 0, 0)):
        entry = await cloud_entry(hass)
        cloud = entry.runtime_data.cloud
        await until(lambda: cloud.state.accepted == 1)
        await broker.queue.put(error)
        await until(lambda: cloud.status == "retry_exhausted")
        await hass.async_block_till_done()
        assert factory.call_count == 4 and broker.closed == 1
        assert cloud._task.done() and cloud._timer is None
        power = bridge_id(entity_registry, entry, "power")
        assert hass.states.get(power).state == "unavailable"
        for _ in range(3):
            await entry.runtime_data.source.async_refresh()
        assert factory.call_count == 4
        report = await async_get_config_entry_diagnostics(hass, entry)
        assert "synthetic-secret-never-log" not in str(report)
        recovered = Broker()
        factory.side_effect = None
        factory.return_value = recovered
        await entry.runtime_data.source.async_refresh(force=True)
        await until(lambda: cloud.state.accepted == 2)
        await hass.async_block_till_done()
        assert hass.states.get(power).state == "0"
        assert factory.call_count == 5 and client.async_profile.await_count == 5
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert recovered.closed == 1


@pytest.mark.parametrize(
    ("reason", "retry_after", "expected", "attempts"),
    [
        (OriginProblem.NETWORK, None, "retry_exhausted", 4),
        (OriginProblem.SERVER, None, "retry_exhausted", 4),
        (OriginProblem.RATE_LIMITED, 3601, "retry_exhausted", 1),
        (OriginProblem.ACCESS_DENIED, None, "account_error", 1),
        (OriginProblem.INVALID_RESPONSE, None, "account_error", 1),
    ],
)
async def test_runtime_origin_failure_ends_cleanly_and_preserves_local_operation(
    hass,
    source,
    entity_registry,
    cloud_dependencies,
    reason,
    retry_after,
    expected,
    attempts,
):
    client, _broker, factory = cloud_dependencies
    client.async_profile.side_effect = OriginError(reason, retry_after_s=retry_after)
    with patch.object(module, "RETRY_DELAYS", (0, 0, 0)):
        entry = await linked(hass, source)
        hass.config_entries.async_update_entry(
            entry, options={module.CLOUD_ENABLED: True}
        )
        cloud = entry.runtime_data.cloud
        await until(lambda: cloud.status == expected)
        await hass.async_block_till_done()
        assert client.async_profile.await_count == attempts
        assert cloud._task.done() and cloud._timer is None
        factory.assert_not_called()
        for _ in range(3):
            await entry.runtime_data.source.async_refresh()
        assert client.async_profile.await_count == attempts
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "power")).state
            == "1500.0"
        )
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
            == "1.234"
        )
        assert (
            hass.states.get(bridge_id(entity_registry, entry, "energy_problem")).state
            == "on"
        )
