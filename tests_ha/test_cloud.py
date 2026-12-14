"""Cloud runtime using synthetic transports; no broker or real account access."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiomqtt
import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.inateck_wallbox import cloud as module
from custom_components.inateck_wallbox._protocol.codec import (
    decode_packet,
    encode_packet,
)
from custom_components.inateck_wallbox._protocol.origin import (
    OriginError,
    OriginInventory,
    OriginProblem,
)
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .test_integration import bridge_id, setup_entry
from .test_origin_flow import DEVICE, TOKEN, UID, account, device


class Broker:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.subscriptions = []
        self.published = []
        self.entered = 0
        self.closed = 0
        self.respond = True
        self.messages = self

    async def __aenter__(self):
        self.entered += 1
        return self

    async def __aexit__(self, *args):
        self.closed += 1

    async def subscribe(self, topics, **kwargs):
        self.subscriptions.append(topics)

    async def publish(self, topic, payload, **kwargs):
        self.published.append((topic, payload, kwargs))
        if topic.endswith("/receive") and self.respond:
            request = decode_packet(payload, device().network_keys)
            assert request.command == 0x52
            m = (
                bytes([0])
                + (100).to_bytes(3, "big")
                + b"\0\0"
                + (2300).to_bytes(2, "big")
                + b"\0\0"
                + (10).to_bytes(4, "big")
            )
            value = b"\0\xc3\0\0\xc3\x02\x0e" + m + b"\xc2\x0a\x05\x14\x2a\x17"
            frame = encode_packet(
                0x53,
                value,
                sequence=request.sequence,
                nonce=123,
                keys=device().network_keys,
            )
            await self.queue.put(
                SimpleNamespace(
                    topic=device().receive_topic, payload=frame, retain=False
                )
            )

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.queue.get()
        if isinstance(item, BaseException):
            raise item
        return item


@pytest.fixture
def cloud_dependencies():
    client = AsyncMock()
    client.async_profile.return_value = account()
    client.async_devices.return_value = OriginInventory((device(),))
    broker = Broker()
    with (
        patch.object(
            module, "async_cached_secret", AsyncMock(return_value="synthetic-key")
        ),
        patch.object(module, "make_origin_client", return_value=client),
        patch.object(module, "mqtt_client", return_value=broker) as factory,
    ):
        yield client, broker, factory


async def linked(hass, source):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "origin": {
                "token": TOKEN,
                "user_id": UID,
                "device_id": DEVICE,
                "auth_id": device().auth_id,
            },
        },
    )
    await hass.async_block_till_done()
    return entry


async def until(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(0.005)


async def test_default_off_never_reads_account_or_opens_broker(
    hass, source, cloud_dependencies
):
    client, _broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    assert entry.runtime_data.cloud.status == "disabled"
    assert not entry.runtime_data.cloud.available("power")
    client.async_profile.assert_not_awaited()
    factory.assert_not_called()


async def test_optional_cloud_reads_and_stop_leave_local_energy_untouched(
    hass, source, entity_registry, cloud_dependencies
):
    _client, broker, _factory = cloud_dependencies
    entry = await linked(hass, source)
    local = entry.runtime_data.source
    total = bridge_id(entity_registry, entry, "total_energy")
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    cloud = entry.runtime_data.cloud
    await until(lambda: cloud.state.accepted > 0)
    await hass.async_block_till_done()
    assert (
        entry.runtime_data.source is local and hass.states.get(total).state == "1.234"
    )
    assert cloud.value("power") == 0 and cloud.value("fresh") is True
    assert cloud.value("broker") is True
    assert set(broker.subscriptions[0]) == {
        (device().receive_topic, 1),
        (account().receive_topic, 1),
    }
    assert all(not q["retain"] for _, _, q in broker.published)
    reads = [
        decode_packet(p, device().network_keys)
        for t, p, _ in broker.published
        if t.endswith("/receive")
    ]
    assert reads and all(p.command == 0x52 for p in reads)
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["cloud"]["validated_replies"] > 0
    assert TOKEN not in str(diagnostic) and device().auth_id not in str(diagnostic)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: False})
    await hass.async_block_till_done()
    assert broker.closed == 1 and cloud._task is None and cloud._timer is None
    assert cloud.status == "disabled" and not cloud.available("power")
    assert hass.states.get(total).state == "1.234"


async def test_broker_ack_without_reply_is_not_live_device_data(
    hass, source, cloud_dependencies
):
    _client, broker, _factory = cloud_dependencies
    broker.respond = False
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await until(lambda: entry.runtime_data.cloud.broker_connected)
    cloud = entry.runtime_data.cloud
    assert not cloud.available("power") and cloud.value("fresh") is False
    assert cloud.status == "waiting_for_device"
    await cloud.async_stop()


async def test_cloud_auth_failure_keeps_local_entry_loaded(
    hass, source, entity_registry, cloud_dependencies
):
    client, _broker, factory = cloud_dependencies
    client.async_profile.side_effect = OriginError(OriginProblem.AUTH_REQUIRED)
    entry = await linked(hass, source)
    local = entry.runtime_data.source
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await until(lambda: entry.runtime_data.cloud.status == "reauth_required")
    assert entry.state is ConfigEntryState.LOADED and entry.runtime_data.source is local
    assert hass.states.get(bridge_id(entity_registry, entry, "power")).state == "1500.0"
    factory.assert_not_called()
    await entry.runtime_data.cloud.async_stop()


async def test_wrong_device_does_not_open_mqtt(hass, source, cloud_dependencies):
    client, _broker, factory = cloud_dependencies
    client.async_devices.return_value = OriginInventory(
        (device(identifier="synthetic-different-device"),)
    )
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await until(lambda: entry.runtime_data.cloud.status == "device_mismatch")
    factory.assert_not_called()
    assert entry.state is ConfigEntryState.LOADED
    await entry.runtime_data.cloud.async_stop()


async def test_unload_closes_cloud_and_queued_updates_cannot_restart_it(
    hass, source, cloud_dependencies
):
    _client, broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    cloud = entry.runtime_data.cloud
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert broker.closed == 1 and cloud._closed and cloud._task is None
    await cloud.async_apply(force=True)
    assert factory.call_count == 1 and cloud._task is None


async def test_concurrent_apply_starts_only_one_observer(
    hass, source, cloud_dependencies
):
    _client, _broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await asyncio.gather(
        entry.runtime_data.cloud.async_apply(), entry.runtime_data.cloud.async_apply()
    )
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    assert factory.call_count == 1
    await entry.runtime_data.cloud.async_stop()


async def test_cloud_raw_energy_has_no_accumulating_statistics(
    hass, source, entity_registry
):
    entry = await setup_entry(hass, source)
    entity = entity_registry.async_get_entity_id(
        "sensor", "inateck_wallbox", entry.entry_id + "_cloud_session_energy"
    )
    assert entity is not None
    assert "state_class" not in hass.states.get(entity).attributes


async def test_mqtt_disconnect_invalidates_data_and_retries_are_bounded(
    hass, source, cloud_dependencies
):
    _client, _broker, factory = cloud_dependencies
    entry = await linked(hass, source)
    with patch.object(module, "RETRY_DELAYS", (0, 0, 0)):
        factory.side_effect = aiomqtt.MqttError("synthetic-secret-never-log")
        hass.config_entries.async_update_entry(
            entry, options={module.CLOUD_ENABLED: True}
        )
        await until(lambda: entry.runtime_data.cloud.status == "retry_exhausted")
        assert factory.call_count == 4
        assert not entry.runtime_data.cloud.available("power")
        assert entry.state is ConfigEntryState.LOADED
        diagnostic = await async_get_config_entry_diagnostics(hass, entry)
        assert "synthetic-secret-never-log" not in str(diagnostic)
        await entry.runtime_data.cloud.async_stop()


async def test_retained_reply_does_not_make_cloud_data_fresh(
    hass, source, cloud_dependencies
):
    _client, broker, _factory = cloud_dependencies
    broker.respond = False
    entry = await linked(hass, source)
    hass.config_entries.async_update_entry(entry, options={module.CLOUD_ENABLED: True})
    await until(lambda: any(t.endswith("/receive") for t, _, _ in broker.published))
    cloud = entry.runtime_data.cloud
    request = next(
        decode_packet(p, device().network_keys)
        for t, p, _ in broker.published
        if t.endswith("/receive")
    )
    frame = encode_packet(
        0x53,
        b"\0\xc3\0\0",
        sequence=request.sequence,
        nonce=123,
        keys=device().network_keys,
    )
    await broker.queue.put(
        SimpleNamespace(topic=device().receive_topic, payload=frame, retain=True)
    )
    await until(lambda: cloud.state.rejected > 0)
    assert cloud.value("fresh") is False and not cloud.available("status")
    await cloud.async_stop()


async def test_options_toggle_controls_only_cloud_transport(
    hass, source, entity_registry, cloud_dependencies
):
    _client, broker, _factory = cloud_dependencies
    entry = await linked(hass, source)
    local = entry.runtime_data.source
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "cloud_readings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {module.CLOUD_ENABLED: True}
    )
    await until(lambda: entry.runtime_data.cloud.state.accepted > 0)
    assert entry.runtime_data.source is local and entry.data["origin"]["token"] == TOKEN
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "cloud_readings"}
    )
    await hass.config_entries.options.async_configure(
        result["flow_id"], {module.CLOUD_ENABLED: False}
    )
    await hass.async_block_till_done()
    assert broker.closed == 1 and entry.runtime_data.source is local
    assert (
        hass.states.get(bridge_id(entity_registry, entry, "total_energy")).state
        == "1.234"
    )
