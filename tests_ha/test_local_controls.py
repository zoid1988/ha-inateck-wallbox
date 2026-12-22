"""Locked HA entities and complete synthetic native-API request lifetimes."""

import asyncio
import base64
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aioesphomeapi import UserService, UserServiceArg, UserServiceArgType
from aioesphomeapi.model import ExecuteServiceResponse, SupportsResponseType
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

from custom_components.inateck_wallbox.button import ChargeButton
from custom_components.inateck_wallbox.control import (
    ACTION,
    OWNER_ENABLED,
    ControlError,
    LocalControls,
)
from custom_components.inateck_wallbox.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.inateck_wallbox.select import CurrentLimit

from .test_integration import setup_entry


@pytest.fixture
async def node(hass, source):
    device, _ = source
    parent = hass.config_entries.async_get_entry(device.config_entry_id)
    service = UserService(
        name=ACTION,
        key=777,
        supports_response=SupportsResponseType.ONLY,
        args=[
            UserServiceArg(
                name=name,
                type=UserServiceArgType.INT
                if name == "amps"
                else UserServiceArgType.STRING,
            )
            for name in [
                "operation",
                "request_id",
                "target_mac",
                "expected_boot",
                "action",
                "amps",
            ]
        ],
    )
    fake = SimpleNamespace(
        calls=[],
        accepted=False,
        boot="ab" * 16,
        target="000000000001",
        phases=["prepared", "ack_only", "confirmed"],
        index=0,
    )

    async def execute(service, data, **kwargs):
        fake.calls.append(dict(data))
        if data["operation"] == "inspect":
            phase = "idle" if fake.accepted else "locked"
        elif data["operation"] == "submit":
            fake.index = 0
            phase = fake.phases[0]
        else:
            fake.index = min(fake.index + 1, len(fake.phases) - 1)
            phase = fake.phases[fake.index]
        return ExecuteServiceResponse(
            success=True,
            response_data=json.dumps(
                {
                    "schema": 1,
                    "request_id": data["request_id"],
                    "boot_id": fake.boot,
                    "target_mac": fake.target,
                    "hardware_accepted": fake.accepted,
                    "ceiling": 16,
                    "offered": [6, 10, 16, 32],
                    "phase": phase,
                    "reason": "hardware_not_accepted" if phase == "locked" else "none",
                    "pending": phase
                    in {
                        "prepared",
                        "awaiting_write",
                        "awaiting_evidence",
                        "ack_only",
                        "evidence_only",
                    },
                    "dispatched": data["operation"] != "inspect",
                    "ack": phase in {"ack_only", "confirmed"},
                    "effect": phase == "confirmed",
                }
            ).encode(),
        )

    fake.execute = execute
    client = SimpleNamespace(
        noise_psk=base64.b64encode(bytes(range(32))).decode(),
        execute_service=AsyncMock(side_effect=execute),
    )
    runtime = SimpleNamespace(
        available=True,
        main_device_entry_id=device.id,
        client=client,
        services={777: service},
    )
    fake.runtime = runtime
    parent.runtime_data = runtime
    parent._async_set_state(hass, ConfigEntryState.LOADED, None)
    yield fake
    parent._async_set_state(hass, ConfigEntryState.NOT_LOADED, None)


async def ready(hass, source, node):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: True})
    await hass.async_block_till_done()
    client = LocalControls(hass, entry, accepted=True, poll_seconds=0)
    node.accepted = True
    await client.async_refresh()
    return entry, client


@pytest.mark.parametrize("value", [None, False, 0, 1, "true"])
async def test_missing_or_nonboolean_owner_consent_blocks_all_rpc(
    hass, source, node, value
):
    entry = await setup_entry(hass, source)
    if value is not None:
        hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: value})
        await hass.async_block_till_done()
    client = LocalControls(hass, entry, accepted=True)
    node.accepted = True
    await client.async_refresh()
    assert client.supported and not client.available and client.status == "disabled"
    for action, amps in (("start", 0), ("stop", 0), ("set_current", 6)):
        with pytest.raises(ControlError, match="disabled"):
            await client.execute(action, amps)
    assert node.calls == [] and not client.owner_enabled


async def test_saved_owner_consent_cannot_unlock_public_build(hass, source, node):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: True})
    await hass.async_block_till_done()
    client = entry.runtime_data.control
    node.accepted = True
    await client.async_refresh()
    assert client.owner_enabled and not client.available and client.status == "locked"
    with pytest.raises(ControlError, match="locked"):
        await client.execute("start")
    assert node.calls == []


@pytest.mark.parametrize("restore", [False, True])
async def test_policy_change_during_inspection_sends_no_submit(
    hass, source, node, restore
):
    entry, client = await ready(hass, source, node)

    async def revoke(service, data, **kwargs):
        result = await node.execute(service, data, **kwargs)
        hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: False})
        if restore:
            hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: True})
        return result

    node.runtime.client.execute_service.side_effect = revoke
    with pytest.raises(ControlError, match="policy_changed"):
        await client.execute("start")
    assert all(call["operation"] == "inspect" for call in node.calls)
    assert not client.available and client.status == "policy_changed"
    await hass.async_block_till_done()


async def test_owner_revocation_after_submit_is_uncertain_without_inverse_or_retry(
    hass, source, node
):
    entry, client = await ready(hass, source, node)

    async def revoke(service, data, **kwargs):
        result = await node.execute(service, data, **kwargs)
        if data["operation"] == "submit":
            hass.config_entries.async_update_entry(
                entry, options={OWNER_ENABLED: False}
            )
        return result

    node.runtime.client.execute_service.side_effect = revoke
    with pytest.raises(ControlError, match="unconfirmed"):
        await client.execute("start")
    assert client.status == "unconfirmed" and not client.available
    assert [
        call["operation"] for call in node.calls if call["operation"] != "inspect"
    ] == ["submit"]
    await hass.async_block_till_done()


async def test_reenabling_owner_consent_refreshes_without_replaying(hass, source, node):
    entry, client = await ready(hass, source, node)
    assert client.available
    hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: False})
    assert not client.available
    await client.async_refresh()
    assert client.status == "disabled" and client.options == []
    hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: True})
    await hass.async_block_till_done()
    await client.async_refresh()
    assert client.available
    assert all(call["operation"] == "inspect" for call in node.calls)


async def test_ha_consent_cannot_override_receiver_owner_policy(hass, source, node):
    _, client = await ready(hass, source, node)

    async def receiver_disabled(service, data, **kwargs):
        response = await node.execute(service, data, **kwargs)
        payload = json.loads(response.response_data)
        payload.update(phase="rejected", reason="disabled", pending=False)
        return replace(response, response_data=json.dumps(payload).encode())

    node.runtime.client.execute_service.side_effect = receiver_disabled
    await client.async_refresh()
    assert client.status == "disabled" and not client.available
    with pytest.raises(ControlError, match="disabled"):
        await client.execute("start")
    assert all(call["operation"] == "inspect" for call in node.calls)


async def test_locked_diagnostics_are_passive_and_omit_control_identity(
    hass, source, node
):
    entry = await setup_entry(hass, source)
    report = await async_get_config_entry_diagnostics(hass, entry)
    summary = report["local_control"]
    assert summary == {
        "release_locked": True,
        "owner_enabled": False,
        "interface_seen": True,
        "status": "locked",
        "monitoring": False,
        "stopped": False,
        "receiver_release": "not_observed",
        "rpc_attempts": {"inspect": 0, "submit": 0, "status": 0},
    }
    encoded = json.dumps(report)
    assert node.calls == []
    for value in (node.boot, node.target, entry.entry_id, source[0].id):
        assert value not in encoded


async def test_diagnostics_count_attempts_without_repeating_or_inventing_success(
    hass, source, node
):
    _, client = await ready(hass, source, node)
    node.phases = ["ack_only", "unconfirmed"]
    with pytest.raises(ControlError, match="unconfirmed"):
        await client.execute("start")
    report = client.diagnostic_summary()
    assert report["status"] == "unconfirmed" and not report["monitoring"]
    assert report["rpc_attempts"] == {"inspect": 2, "submit": 1, "status": 1}
    before = len(node.calls)
    client.diagnostic_summary()
    assert len(node.calls) == before


async def test_public_release_lock_sends_no_rpc_even_for_direct_handler(
    hass, source, node, entity_registry
):
    entry = await setup_entry(hass, source)
    control = entry.runtime_data.control
    assert control.supported and not control.available
    await control.async_refresh()
    with pytest.raises(ControlError, match="locked"):
        await control.execute("start")
    with pytest.raises(HomeAssistantError):
        await ChargeButton(entry, "start").async_press()
    entities = [
        e
        for e in entity_registry.entities.values()
        if e.unique_id.startswith(entry.entry_id + "_control_")
        and e.domain in {"button", "select"}
    ]
    assert len(entities) == 3 and all(e.disabled for e in entities)
    assert {e.domain for e in entities} == {"button", "select"}
    assert node.calls == []


async def test_receiver_lock_is_independent_of_ha_lock(hass, source, node):
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: True})
    await hass.async_block_till_done()
    client = LocalControls(hass, entry, accepted=True, poll_seconds=0)
    with pytest.raises(ControlError, match="locked"):
        await client.execute("start")
    assert [c["operation"] for c in node.calls] == ["inspect"]


async def test_entities_appear_when_receiver_metadata_arrives_later(
    hass, source, node, entity_registry
):
    saved = node.runtime.services
    node.runtime.services = {}
    entry = await setup_entry(hass, source)
    assert not any(
        e.unique_id == entry.entry_id + "_control_start"
        for e in entity_registry.entities.values()
    )
    node.runtime.services = saved
    await entry.runtime_data.control.async_refresh()
    await hass.async_block_till_done()
    assert any(
        e.unique_id == entry.entry_id + "_control_start" and e.disabled
        for e in entity_registry.entities.values()
    )
    assert node.calls == []


@pytest.mark.parametrize("action,amps", [("start", 0), ("stop", 0), ("set_current", 6)])
async def test_full_request_waits_for_confirmed_feedback(
    hass, source, node, action, amps
):
    entry, client = await ready(hass, source, node)
    assert await client.execute(action, amps) == "confirmed"
    calls = node.calls
    assert [c["operation"] for c in calls] == [
        "inspect",
        "inspect",
        "submit",
        "status",
        "status",
    ]
    ids = {c["request_id"] for c in calls if c["operation"] != "inspect"}
    assert len(ids) == 1
    assert all(
        c["expected_boot"] == "ab" * 16 for c in calls if c["operation"] != "inspect"
    )
    assert sum(c["operation"] == "submit" for c in calls) == 1
    assert entry.runtime_data.source.value("current_limit") == 13


@pytest.mark.parametrize(
    "phases",
    [
        ["prepared", "ack_only", "unconfirmed"],
        ["prepared", "evidence_only", "unconfirmed"],
        ["prepared", "rejected"],
    ],
)
async def test_partial_or_rejected_results_never_become_success_or_retry(
    hass, source, node, phases
):
    _, client = await ready(hass, source, node)
    node.phases = phases
    with pytest.raises(ControlError):
        await client.execute("stop")
    assert client.status in {"unconfirmed", "rejected"}
    assert sum(c["operation"] == "submit" for c in node.calls) == 1


@pytest.mark.parametrize(
    "change", ["boot", "target", "offline", "bad_success", "exception"]
)
async def test_connection_or_response_changes_after_submit_are_unconfirmed(
    hass, source, node, change
):
    _, client = await ready(hass, source, node)

    async def execute(service, data, **kwargs):
        if data["operation"] == "status":
            if change == "boot":
                node.boot = "cd" * 16
            elif change == "target":
                node.target = "000000000002"
            elif change == "offline":
                node.runtime.available = False
            elif change == "exception":
                raise RuntimeError("private-peer-marker")
        result = await node.execute(service, data, **kwargs)
        if data["operation"] == "status" and change == "bad_success":
            payload = json.loads(result.response_data)
            payload.update(phase="confirmed", pending=False, ack=False, effect=True)
            result = replace(result, response_data=json.dumps(payload).encode())
        return result

    node.runtime.client.execute_service.side_effect = execute
    with pytest.raises(ControlError, match="unconfirmed"):
        await client.execute("start")
    assert client.status == "unconfirmed"
    assert sum(c["operation"] == "submit" for c in node.calls) == 1


async def test_limit_options_respect_ceiling_and_do_not_optimistically_change_reading(
    hass, source, node
):
    entry, client = await ready(hass, source, node)
    assert client.options == [6, 10, 16]
    with pytest.raises(ControlError, match="installation_limit"):
        await client.execute("set_current", 32)
    assert not any(c["operation"] == "submit" for c in node.calls)
    original = entry.runtime_data.control
    entry.runtime_data.control = client
    selector = CurrentLimit(entry)
    assert (
        selector.current_option is None
    )  # Measured 13 A is not an offered test option.
    await client.execute("set_current", 6)
    assert selector.current_option is None
    assert entry.runtime_data.source.value("current_limit") == 13

    entry.runtime_data.control = original


async def test_unload_cancels_monitoring_without_resending_or_inverse_command(
    hass, source, node
):
    entry, client = await ready(hass, source, node)
    waiting = asyncio.Event()

    async def execute(service, data, **kwargs):
        if data["operation"] == "submit":
            node.calls.append(dict(data))
            waiting.set()
            await asyncio.Event().wait()
        return await node.execute(service, data, **kwargs)

    node.runtime.client.execute_service.side_effect = execute
    task = asyncio.create_task(client.execute("start"))
    await waiting.wait()
    assert not client.available
    with pytest.raises(ControlError, match="busy"):
        await client.execute("stop")
    await client.async_stop()
    assert task.cancelled() and client.status == "unconfirmed"
    assert [c["operation"] for c in node.calls if c["operation"] != "inspect"] == [
        "submit"
    ]
    replacement = LocalControls(hass, entry, accepted=True, poll_seconds=0)
    node.runtime.client.execute_service.side_effect = node.execute
    await replacement.async_refresh()
    assert sum(c["operation"] == "submit" for c in node.calls) == 1


async def test_existing_receiver_request_is_observed_without_another_submit(
    hass, source, node
):
    _, client = await ready(hass, source, node)

    async def execute(service, data, **kwargs):
        reply = await node.execute(service, data, **kwargs)
        payload = json.loads(reply.response_data)
        payload.update(phase="ack_only", pending=True, ack=True)
        return replace(reply, response_data=json.dumps(payload).encode())

    node.runtime.client.execute_service.side_effect = execute
    await client.async_refresh()
    assert client.status == "ack_only" and not client.available
    with pytest.raises(ControlError, match="busy"):
        await client.execute("start")
    assert all(c["operation"] == "inspect" for c in node.calls)


async def test_cancel_before_dispatch_sends_nothing(hass, source, node):
    _, client = await ready(hass, source, node)
    node.calls.clear()
    waiting = asyncio.Event()

    async def execute(service, data, **kwargs):
        node.calls.append(dict(data))
        waiting.set()
        await asyncio.Event().wait()

    node.runtime.client.execute_service.side_effect = execute
    task = asyncio.create_task(client.execute("start"))
    await waiting.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert client.status == "cancelled"
    assert [c["operation"] for c in node.calls] == ["inspect"]


async def test_deadline_is_bounded_and_does_not_retry(hass, source, node):
    _, client = await ready(hass, source, node)
    client._timeout_seconds = 0.01
    node.phases = ["ack_only"]
    with pytest.raises(ControlError, match="unconfirmed"):
        await client.execute("stop")
    assert sum(c["operation"] == "submit" for c in node.calls) == 1


async def test_unknown_backend_error_text_never_reaches_user_or_log(
    hass, source, node, caplog
):
    _, client = await ready(hass, source, node)

    async def execute(*args, **kwargs):
        raise RuntimeError("private-token-shaped-marker")

    node.runtime.client.execute_service.side_effect = execute
    with pytest.raises(ControlError) as error:
        await client.execute("start")
    assert str(error.value) == "unconfirmed"
    assert "private-token-shaped-marker" not in caplog.text


@pytest.fixture(scope="module")
def native_rpc_binary(tmp_path_factory):
    import shutil
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    path = tmp_path_factory.mktemp("native-control-rpc") / "rpc"
    result = subprocess.run(
        [
            shutil.which("c++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O1",
            "-I",
            str(root / "include"),
            str(root / "tests/native/control_bridge_rpc.cpp"),
            "-o",
            str(path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return path


@pytest.mark.parametrize(
    "action,amps,scenario,expected",
    [
        ("start", 0, "success", "confirmed"),
        ("stop", 0, "success", "confirmed"),
        ("set_current", 6, "success", "confirmed"),
        ("stop", 0, "no_effect", "unconfirmed"),
        ("start", 0, "no_ack", "unconfirmed"),
        ("start", 0, "restart", "unconfirmed"),
    ],
)
async def test_ha_handler_through_actual_native_bridge(
    hass, source, node, native_rpc_binary, action, amps, scenario, expected
):
    process = await asyncio.create_subprocess_exec(
        str(native_rpc_binary),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    entry = await setup_entry(hass, source)
    hass.config_entries.async_update_entry(entry, options={OWNER_ENABLED: True})
    await hass.async_block_till_done()
    original = entry.runtime_data.control
    client = LocalControls(hass, entry, accepted=True, poll_seconds=0)
    calls = []

    async def execute(service, data, **kwargs):
        calls.append(dict(data))
        values = [
            data["operation"],
            data["request_id"],
            data["target_mac"] or "-",
            data["expected_boot"] or "-",
            data["action"] or "-",
            str(data["amps"]),
            scenario,
        ]
        process.stdin.write((" ".join(values) + "\n").encode())
        await process.stdin.drain()
        payload = await process.stdout.readline()
        assert payload, "Native bridge exited without response"
        return ExecuteServiceResponse(success=True, response_data=payload)

    node.runtime.client.execute_service.side_effect = execute
    try:
        await client.async_refresh()
        entry.runtime_data.control = client
        if expected == "confirmed":
            if action == "set_current":
                await CurrentLimit(entry).async_select_option(f"{amps} A")
            else:
                await ChargeButton(entry, action).async_press()
            assert client.status == "confirmed"
        else:
            with pytest.raises(HomeAssistantError):
                await ChargeButton(entry, action).async_press()
            assert client.status == "unconfirmed"
        process.stdin.write(b"stats\n")
        await process.stdin.drain()
        assert int(await process.stdout.readline()) == 1
        assert sum(c["operation"] == "submit" for c in calls) == 1
    finally:
        entry.runtime_data.control = original
        await client.async_stop()
        process.stdin.close()
        await process.wait()


async def test_source_change_during_inspection_sends_no_command(hass, source, node):
    entry, client = await ready(hass, source, node)
    before = dict(entry.data)

    async def execute(service, data, **kwargs):
        reply = await node.execute(service, data, **kwargs)
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "source_device_id": "changed-source"}
        )
        return reply

    node.runtime.client.execute_service.side_effect = execute
    try:
        with pytest.raises(ControlError, match="unconfirmed"):
            await client.execute("start")
        assert not any(c["operation"] == "submit" for c in node.calls)
    finally:
        hass.config_entries.async_update_entry(entry, data=before)


async def test_optional_runtime_version_mismatch_does_not_break_readings(
    hass, source, node
):
    del node.runtime.services
    entry = await setup_entry(hass, source)
    assert entry.runtime_data.control.status == "unsupported"
    assert entry.runtime_data.source.available("power")
    assert node.calls == []
