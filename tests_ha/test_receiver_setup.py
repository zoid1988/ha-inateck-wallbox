"""Real HA options flows and API models; synthetic ESP/Origin transports only."""

import asyncio
import base64
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from aioesphomeapi import UserService, UserServiceArg, UserServiceArgType
from aioesphomeapi.model import ExecuteServiceResponse, SupportsResponseType
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType

from custom_components.inateck_wallbox._protocol.receiver_setup import (
    ACTION,
    ARGUMENTS,
    ReceiverSetupError,
)
from custom_components.inateck_wallbox.receiver_setup import (
    BINDING,
    async_receiver_setup,
)

from .test_integration import bridge_id, setup_entry
from .test_origin_flow import SECRET, TOKEN, UID, account, device

MAC = "000000000001"


@pytest.fixture
async def endpoint(hass, source):
    receiver, _ = source
    entry = hass.config_entries.async_get_entry(receiver.config_entry_id)
    service = UserService(
        name=ACTION,
        key=123,
        supports_response=SupportsResponseType.ONLY,
        args=[
            UserServiceArg(name=name, type=UserServiceArgType.STRING)
            for name in sorted(ARGUMENTS)
        ],
    )
    calls = []
    configured = False

    async def execute(service, data, **kwargs):
        nonlocal configured
        calls.append(dict(data))
        if data["operation"] != "inspect":
            configured = data["operation"] == "install"
        return ExecuteServiceResponse(
            success=True,
            response_data=json.dumps(
                {
                    "schema": 1,
                    "request_id": data["request_id"],
                    "target_mac": MAC,
                    "result": {
                        "inspect": "inspected",
                        "install": "stored",
                        "erase": "erased",
                    }[data["operation"]],
                    "configured": configured,
                }
            ).encode(),
        )

    client = SimpleNamespace(
        noise_psk=base64.b64encode(bytes(range(32))).decode(),
        execute_service=AsyncMock(side_effect=execute),
    )
    runtime = SimpleNamespace(
        available=True,
        main_device_entry_id=receiver.id,
        client=client,
        services={service.key: service},
    )
    entry.runtime_data = runtime
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    yield SimpleNamespace(entry=entry, runtime=runtime, calls=calls, execute=execute)
    entry._async_set_state(hass, ConfigEntryState.NOT_LOADED, None)


@pytest.fixture
async def linked(hass, source):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "origin": {
                "token": TOKEN,
                "user_id": UID,
                "device_id": "synthetic-origin-device",
                "auth_id": "synthetic-auth",
                "mac_address": "00:00:00:00:00:01",
            },
        },
    )
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def provisioning_origin():
    client = AsyncMock()
    client.async_profile.return_value = account()
    client.async_devices.return_value = SimpleNamespace(
        devices=(replace(device(), mac_address="00:00:00:00:00:01"),)
    )
    with (
        patch(
            "custom_components.inateck_wallbox.receiver_setup.async_cached_secret",
            AsyncMock(return_value=SECRET),
        ),
        patch(
            "custom_components.inateck_wallbox.receiver_setup.make_origin_client",
            return_value=client,
        ),
    ):
        yield client


async def begin(hass, entry, step="receiver_setup"):
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert step in menu["menu_options"]
    return await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": step}
    )


async def complete(hass, result):
    for _ in range(3):
        if result["type"] not in {
            FlowResultType.SHOW_PROGRESS,
            FlowResultType.SHOW_PROGRESS_DONE,
        }:
            return result
        await hass.async_block_till_done()
        result = await hass.config_entries.options.async_configure(result["flow_id"])
    raise AssertionError("Flow did not finish")


async def test_ui_confirmed_store_preserves_entities_options_and_avoids_bus_secrets(
    hass, source, linked, endpoint, provisioning_origin, entity_registry, caplog
):
    entry = linked
    before = dict(entry.options)
    entity = bridge_id(entity_registry, entry, "total_energy")
    events = []
    unsub = hass.bus.async_listen("call_service", lambda e: events.append(e.data))
    result = await begin(hass, entry)
    assert endpoint.calls == []
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": False}
    )
    assert result["errors"] == {"base": "receiver_consent"} and not endpoint.calls
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    result = await complete(hass, result)
    unsub()
    assert (
        result["type"] is FlowResultType.ABORT
        and result["reason"] == "receiver_provisioned"
    )
    assert [c["operation"] for c in endpoint.calls] == ["inspect", "install"]
    assert endpoint.calls[0]["material"] == "" and endpoint.calls[1][
        "material"
    ].startswith("10")
    assert entry.data[BINDING] == {
        "source_device": source[0].id,
        "wallbox_mac": MAC,
        "schema": 1,
    }
    assert dict(entry.options) == before
    assert bridge_id(entity_registry, entry, "total_energy") == entity
    assert hass.states.get(entity).state == "1.234"
    assert endpoint.calls[1]["material"] not in str(entry.data)
    assert not events
    assert endpoint.calls[1]["material"] not in caplog.text and TOKEN not in caplog.text
    provisioning_origin.async_profile.assert_awaited_once()


@pytest.mark.parametrize(
    "bad,reason",
    [
        ("offline", "receiver_unavailable"),
        ("unencrypted", "receiver_encryption"),
        ("subdevice", "receiver_unavailable"),
        ("no_action", "receiver_unsupported"),
        ("no_response", "receiver_unsupported"),
        ("bad_args", "receiver_unsupported"),
    ],
)
async def test_unsupported_or_insecure_receiver_never_fetches_keys(
    hass, linked, endpoint, provisioning_origin, bad, reason
):
    runtime = endpoint.runtime
    service = next(iter(runtime.services.values()))
    if bad == "offline":
        runtime.available = False
    elif bad == "unencrypted":
        runtime.client.noise_psk = None
    elif bad == "subdevice":
        runtime.main_device_entry_id = "other-device"
    elif bad == "no_action":
        runtime.services = {}
    elif bad == "no_response":
        runtime.services = {
            123: replace(service, supports_response=SupportsResponseType.NONE)
        }
    else:
        runtime.services = {123: replace(service, args=[])}
    with pytest.raises(ReceiverSetupError, match=reason):
        await async_receiver_setup(hass, linked, "install")
    provisioning_origin.async_profile.assert_not_awaited()
    assert not endpoint.calls


@pytest.mark.parametrize(
    "bad,reason",
    [
        ("target", "receiver_response"),
        ("nonce", "receiver_response"),
        ("schema", "receiver_response"),
        ("timeout", "receiver_response"),
        ("failure", "receiver_response"),
        ("storage", "receiver_storage"),
    ],
)
async def test_unconfirmed_write_never_marks_setup_success_or_retries(
    hass, linked, endpoint, provisioning_origin, bad, reason
):
    async def execute(service, data, **kw):
        response = await endpoint.execute(service, data, **kw)
        if data["operation"] == "inspect":
            return response
        if bad == "timeout":
            raise TimeoutError("secret-upstream-exception")
        if bad == "failure":
            return replace(
                response, success=False, error_message="secret-upstream-error"
            )
        payload = json.loads(response.response_data)
        if bad == "target":
            payload["target_mac"] = "000000000002"
        if bad == "nonce":
            payload["request_id"] = "old"
        if bad == "schema":
            payload["schema"] = 2
        if bad == "storage":
            payload["result"] = "storage_error"
        return replace(response, response_data=json.dumps(payload).encode())

    endpoint.runtime.client.execute_service.side_effect = execute
    result = await begin(hass, linked)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    result = await complete(hass, result)
    assert result["type"] is FlowResultType.FORM and result["errors"] == {
        "base": reason
    }
    assert BINDING not in linked.data
    await hass.async_block_till_done()
    assert len(endpoint.calls) == 2
    assert "secret-upstream" not in str(result)


async def test_wrong_inventory_or_receiver_target_cannot_receive_keys(
    hass, linked, endpoint, provisioning_origin
):
    provisioning_origin.async_devices.return_value = SimpleNamespace(
        devices=(replace(device(), mac_address="00:00:00:00:00:02"),)
    )
    with pytest.raises(ReceiverSetupError, match="receiver_identity"):
        await async_receiver_setup(hass, linked, "install")
    assert [c["operation"] for c in endpoint.calls] == ["inspect"]


async def test_erase_works_after_origin_unlink_and_keeps_energy(
    hass, linked, endpoint, provisioning_origin
):
    await async_receiver_setup(hass, linked, "install")
    data = dict(linked.data)
    data.pop("origin")
    hass.config_entries.async_update_entry(linked, data=data)
    endpoint.calls.clear()
    provisioning_origin.reset_mock()
    result = await begin(hass, linked, "receiver_remove")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    result = await complete(hass, result)
    assert result["reason"] == "receiver_erased"
    assert [c["operation"] for c in endpoint.calls] == ["inspect", "erase"]
    assert all(c["material"] == "" for c in endpoint.calls)
    assert BINDING not in linked.data and "origin" not in linked.data
    provisioning_origin.async_profile.assert_not_awaited()


async def test_cancel_before_dispatch_leaves_esp_unchanged(
    hass, linked, endpoint, provisioning_origin
):
    started = asyncio.Event()

    async def wait(*args):
        started.set()
        await asyncio.Event().wait()

    provisioning_origin.async_profile.side_effect = wait
    result = await begin(hass, linked)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    await started.wait()
    hass.config_entries.options.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    assert [c["operation"] for c in endpoint.calls] == ["inspect"]
    assert BINDING not in linked.data


async def test_source_change_during_account_request_blocks_dispatch(
    hass, linked, endpoint, provisioning_origin
):
    async def change(*args):
        hass.config_entries.async_update_entry(
            linked, data={**linked.data, "source_device_id": "changed"}
        )
        return account()

    provisioning_origin.async_profile.side_effect = change
    with pytest.raises(ReceiverSetupError, match="receiver_identity"):
        await async_receiver_setup(hass, linked, "install")
    assert [c["operation"] for c in endpoint.calls] == ["inspect"]


async def test_real_native_api_rpc_serializes_and_correlates_without_network(endpoint):
    """Use the actual pinned API client's RPC; replace only its socket boundary."""
    from aioesphomeapi import APIClient, APIVersion
    from aioesphomeapi.api_pb2 import ExecuteServiceResponse as WireResponse

    callback = None
    sent = []
    cleaned = []

    def subscribe(fn, types):
        nonlocal callback
        callback = fn
        return lambda: cleaned.append(True)

    def send(message):
        sent.append(message)
        callback(
            WireResponse(call_id=message.call_id, success=True, response_data=b"{}")
        )

    connection = SimpleNamespace(
        api_version=APIVersion(1, 14), add_message_callback=subscribe, send_message=send
    )
    client = APIClient(
        "receiver.example.test", 6053, "", noise_psk=endpoint.runtime.client.noise_psk
    )
    service = next(iter(endpoint.runtime.services.values()))
    payload = {
        "operation": "install",
        "request_id": "ab" * 16,
        "target_mac": MAC,
        "material": "synthetic-credential-marker",
    }
    with (
        patch.object(APIClient, "_get_connection", return_value=connection),
        patch.object(APIClient, "api_version", APIVersion(1, 14)),
    ):
        response = await client.execute_service(
            service, payload, return_response=True, timeout=1
        )
    assert response.success and response.call_id == sent[0].call_id
    assert {
        arg.name: value.string_
        for arg, value in zip(service.args, sent[0].args, strict=True)
    } == payload
    assert cleaned == [True]


async def test_cancellation_after_dispatch_does_not_retry_or_claim_success(
    hass, linked, endpoint, provisioning_origin
):
    dispatched = asyncio.Event()
    cancelled = asyncio.Event()

    async def execute(service, data, **kwargs):
        if data["operation"] == "inspect":
            return await endpoint.execute(service, data, **kwargs)
        endpoint.calls.append(dict(data))
        dispatched.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    endpoint.runtime.client.execute_service.side_effect = execute
    result = await begin(hass, linked)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    await dispatched.wait()
    with pytest.raises(ReceiverSetupError, match="receiver_busy"):
        await async_receiver_setup(hass, linked, "erase")
    hass.config_entries.options.async_abort(result["flow_id"])
    await cancelled.wait()
    await hass.async_block_till_done()
    assert [c["operation"] for c in endpoint.calls] == ["inspect", "install"]
    assert BINDING not in linked.data
    assert not hass.data["inateck_wallbox"]["receiver_setup_locks"][
        linked.data["source_device_id"]
    ].locked()


async def test_inspection_of_wrong_ble_target_stops_before_origin_fetch(
    hass, linked, endpoint, provisioning_origin
):
    async def execute(service, data, **kwargs):
        response = await endpoint.execute(service, data, **kwargs)
        payload = json.loads(response.response_data)
        payload["target_mac"] = "000000000002"
        payload["result"] = "target_mismatch"
        return replace(response, response_data=json.dumps(payload).encode())

    endpoint.runtime.client.execute_service.side_effect = execute
    with pytest.raises(ReceiverSetupError, match="receiver_response"):
        await async_receiver_setup(hass, linked, "install")
    provisioning_origin.async_profile.assert_not_awaited()
    assert len(endpoint.calls) == 1


async def test_storage_error_can_be_explicitly_repaired(
    hass, linked, endpoint, provisioning_origin
):
    async def execute(service, data, **kwargs):
        response = await endpoint.execute(service, data, **kwargs)
        if data["operation"] == "inspect":
            payload = json.loads(response.response_data)
            payload["result"] = "storage_error"
            return replace(response, response_data=json.dumps(payload).encode())
        return response

    endpoint.runtime.client.execute_service.side_effect = execute
    await async_receiver_setup(hass, linked, "install")
    assert BINDING in linked.data
    assert [c["operation"] for c in endpoint.calls] == ["inspect", "install"]


async def test_confirmed_install_can_bind_replacement_but_never_erase_old_source(
    hass, linked, endpoint, provisioning_origin
):
    hass.config_entries.async_update_entry(
        linked,
        data={
            **linked.data,
            BINDING: {
                "source_device": "retired-receiver",
                "wallbox_mac": MAC,
                "schema": 1,
            },
        },
    )
    with pytest.raises(ReceiverSetupError, match="receiver_identity"):
        await async_receiver_setup(hass, linked, "erase")
    assert not endpoint.calls
    await async_receiver_setup(hass, linked, "install")
    assert (
        linked.data[BINDING]["source_device"] == endpoint.runtime.main_device_entry_id
    )
