"""Explicit UI-only key handoff using HA's existing encrypted ESPHome client.

No new socket, HA service-bus payload, MQTT, password storage or automatic retry.
The ESPHome runtime bridge is deliberately version-scoped and tested separately.
"""

import asyncio
import base64
import json
import secrets

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr

from ._protocol.origin import OriginSession
from ._protocol.receiver_setup import (
    ACTION,
    ARGUMENTS,
    ReceiverSetupError,
    network_material,
    normalize_mac,
    validate_reply,
)
from .const import CONF_SOURCE_DEVICE, DOMAIN
from .origin_account import async_cached_secret, make_origin_client

BINDING = "receiver_binding"


def receiver_endpoint(hass, device_id):
    device = dr.async_get(hass).async_get(device_id)
    if not device:
        raise ReceiverSetupError("receiver_unavailable")
    entry = hass.config_entries.async_get_entry(device.config_entry_id)
    if entry is None or entry.domain != "esphome":
        raise ReceiverSetupError("receiver_unavailable")
    runtime = getattr(entry, "runtime_data", None)
    if (
        entry.state is not ConfigEntryState.LOADED
        or runtime is None
        or not runtime.available
        or runtime.main_device_entry_id != device_id
    ):
        raise ReceiverSetupError("receiver_unavailable")
    # Check the effective client key as well as saved config; never send material
    # over a keyless connection, even if a stale entry says encryption is enabled.
    try:
        key = base64.b64decode(runtime.client.noise_psk or "", validate=True)
    except (ValueError, TypeError):
        key = b""
    if len(key) != 32 or not any(key):
        raise ReceiverSetupError("receiver_encryption")
    services = [s for s in runtime.services.values() if s.name == ACTION]
    if len(services) != 1:
        raise ReceiverSetupError("receiver_unsupported")
    service = services[0]
    # Import only after ESPHome is configured; cloud-only needs no ESPHome library.
    from aioesphomeapi import UserServiceArgType
    from aioesphomeapi.model import SupportsResponseType

    if (
        len(service.args) != 4
        or {a.name for a in service.args} != ARGUMENTS
        or any(a.type != UserServiceArgType.STRING for a in service.args)
        or service.supports_response != SupportsResponseType.ONLY
    ):
        raise ReceiverSetupError("receiver_unsupported")
    return runtime, service


async def _call(hass, source, operation, target, material=""):
    runtime, service = receiver_endpoint(hass, source)
    transaction = secrets.token_hex(16)
    try:
        response = await runtime.client.execute_service(
            service,
            {
                "operation": operation,
                "request_id": transaction,
                "target_mac": target,
                "material": material,
            },
            return_response=True,
            timeout=10,
        )
        if (
            response is None
            or response.success is not True
            or not isinstance(response.response_data, bytes)
            or len(response.response_data) > 1024
        ):
            raise ReceiverSetupError("receiver_response")
        data = json.loads(response.response_data)
    except asyncio.CancelledError:
        raise
    except ReceiverSetupError:
        raise
    except Exception:
        # Peer/library exceptions may contain credentials. No chained traceback.
        raise ReceiverSetupError("receiver_response") from None
    # Reject a source replaced/disconnected while waiting for confirmation.
    if receiver_endpoint(hass, source)[0] is not runtime:
        raise ReceiverSetupError("receiver_unavailable")
    return validate_reply(data, transaction, target, operation)


async def async_receiver_setup(hass, entry, operation):
    source = entry.data.get(CONF_SOURCE_DEVICE)
    link = dict(entry.data.get("origin", {}))
    binding = entry.data.get(BINDING, {})
    if operation not in {"install", "erase"}:
        raise ReceiverSetupError("receiver_response")
    if operation == "install" and not link:
        raise ReceiverSetupError("origin_required")
    if operation == "erase" and binding and binding.get("source_device") != source:
        raise ReceiverSetupError("receiver_identity")
    target = normalize_mac(link.get("mac_address") or binding.get("wallbox_mac"))
    receiver_endpoint(hass, source)
    locks = hass.data.setdefault(DOMAIN, {}).setdefault("receiver_setup_locks", {})
    lock = locks.setdefault(source, asyncio.Lock())
    if lock.locked():
        raise ReceiverSetupError("receiver_busy")
    async with lock, asyncio.timeout(45):
        await _call(hass, source, "inspect", target)
        material = ""
        if operation == "install":
            secret = await async_cached_secret(hass)
            if secret is None:
                raise ReceiverSetupError("receiver_login")
            client = make_origin_client(hass, secret)
            account = await client.async_profile(
                OriginSession(link["token"], link["user_id"])
            )
            inventory = await client.async_devices(account)
            devices = [
                d
                for d in inventory.devices
                if d.device_id == link.get("device_id")
                and d.auth_id == link.get("auth_id")
            ]
            if (
                len(devices) != 1
                or normalize_mac(devices[0].mac_address) != target
                or (
                    devices[0].product_model_code != 5242913
                    and devices[0].product_model != "VCS-Z4-22S"
                )
            ):
                raise ReceiverSetupError("receiver_identity")
            material = network_material(devices[0].network_keys)
        # Nothing automatically follows a changed binding/account or source.
        if (
            entry.data.get(CONF_SOURCE_DEVICE) != source
            or dict(entry.data.get("origin", {})) != link
        ):
            raise ReceiverSetupError("receiver_identity")
        try:
            await _call(hass, source, operation, target, material)
        finally:
            material = ""
        if (
            entry.data.get(CONF_SOURCE_DEVICE) != source
            or dict(entry.data.get("origin", {})) != link
        ):
            raise ReceiverSetupError("receiver_identity")
        # Do not publish/save any credentials. Local erase works after Origin unlink.
        data = dict(entry.data)
        if operation == "install":
            data[BINDING] = {
                "source_device": source,
                "wallbox_mac": target,
                "schema": 1,
            }
        else:
            data.pop(BINDING, None)
        hass.config_entries.async_update_entry(entry, data=data)
